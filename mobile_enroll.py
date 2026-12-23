"""Mobile-friendly face enrollment & live attendance web server for AttendanceSystem."""
from argparse import ArgumentParser
from contextlib import closing
import csv
from datetime import datetime
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import logging
from pathlib import Path
import re
import secrets
import sqlite3
import ssl
import threading
from urllib.error import URLError
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import urlopen

import cv2
import numpy as np

from web_ui import INDEX_HTML

BASE = Path(__file__).resolve().parent
DB = BASE / "attendance.db"
FACES = BASE / "known_faces"
LOCK = threading.Lock()
MAX_BODY = 6 * 1024 * 1024

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def init_db(db_path: Path = DB) -> None:
    """Create or migrate students and Attendance tables."""
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cols = [
            row[1]
            for row in conn.execute("PRAGMA table_info(students)").fetchall()
        ]
        if cols and "enrollment_number" not in cols:
            conn.execute("ALTER TABLE students RENAME TO students_legacy")
            cols = []

        if not cols:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS students (
                    enrollment_number TEXT PRIMARY KEY COLLATE NOCASE,
                    name TEXT NOT NULL,
                    photo BLOB NOT NULL,
                    enrolled_at TEXT NOT NULL
                )
                """
            )
            legacy = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='students_legacy'"
            ).fetchone()
            if legacy:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO students (enrollment_number, name, photo, enrolled_at)
                    SELECT name, name, photo, enrolled_at FROM students_legacy
                    """
                )
                conn.execute("DROP TABLE students_legacy")

        att_cols = [
            row[1]
            for row in conn.execute("PRAGMA table_info(Attendance)").fetchall()
        ]
        if not att_cols:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS Attendance (
                    Name TEXT NOT NULL,
                    EnrollmentNumber TEXT NOT NULL DEFAULT '',
                    Date TEXT NOT NULL,
                    Time TEXT NOT NULL,
                    UNIQUE(Name, EnrollmentNumber, Date)
                )
                """
            )
        elif "EnrollmentNumber" not in att_cols:
            conn.execute(
                "ALTER TABLE Attendance ADD COLUMN EnrollmentNumber TEXT NOT NULL DEFAULT ''"
            )


def _safe_filename_part(value: str) -> str:
    return re.sub(r"\s+", "_", value.strip())


def _find_haar_cascade() -> str:
    """Locate haarcascade_frontalface_default.xml across pip and Debian/Pi OpenCV builds."""
    candidates = []
    cv_data = getattr(cv2, "data", None)
    if cv_data is not None and getattr(cv_data, "haarcascades", None):
        candidates.append(Path(cv_data.haarcascades) / "haarcascade_frontalface_default.xml")
    candidates.extend([
        Path(cv2.__file__).resolve().parent / "data" / "haarcascade_frontalface_default.xml",
        Path("/usr/share/opencv4/haarcascades/haarcascade_frontalface_default.xml"),
        Path("/usr/share/opencv/haarcascades/haarcascade_frontalface_default.xml"),
    ])
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError("Face detector XML not found. Install opencv-data or opencv-python.")


def save_student(name: str, enrollment_number: str, photo: bytes) -> dict:
    """Validate, detect single face, and persist student to known_faces/ and SQLite."""
    name = name.strip()
    enrollment_number = enrollment_number.strip()

    if not re.fullmatch(r"[A-Za-z0-9 _-]{1,80}", name):
        raise ValueError(
            "Name: use 1-80 letters, numbers, spaces, hyphens, or underscores."
        )
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", enrollment_number):
        raise ValueError(
            "Enrollment number: use 1-32 letters, numbers, hyphens, or underscores."
        )

    img = cv2.imdecode(np.frombuffer(photo, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Please provide a valid image.")
    if img.shape[0] * img.shape[1] > 16_000_000:
        raise ValueError("Image dimensions are too large.")

    scale = min(1.0, 1280 / max(img.shape[:2]))
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    detector = cv2.CascadeClassifier(_find_haar_cascade())
    if detector.empty():
        raise RuntimeError("Face detector unavailable.")

    faces = detector.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))
    if len(faces) != 1:
        raise ValueError(
            "Please take a clear front-facing photo with exactly one face visible."
        )

    ok, encoded = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("Could not process the photo.")
    data = encoded.tobytes()

    FACES.mkdir(parents=True, exist_ok=True)
    filename = f"{enrollment_number}__{_safe_filename_part(name)}.jpg"
    path = FACES / filename
    enrolled_at = datetime.now().astimezone().isoformat(timespec="seconds")

    with LOCK:
        for existing in FACES.iterdir():
            if not existing.is_file():
                continue
            existing_id = existing.stem.split("__", 1)[0]
            if existing_id.casefold() == enrollment_number.casefold():
                raise ValueError(
                    f"Enrollment number '{enrollment_number}' is already enrolled."
                )

        init_db(DB)
        with closing(sqlite3.connect(DB)) as conn, conn:
            row = conn.execute(
                "SELECT 1 FROM students WHERE enrollment_number=?",
                (enrollment_number,),
            ).fetchone()
            if row:
                raise ValueError(
                    f"Enrollment number '{enrollment_number}' is already enrolled."
                )
            created = False
            try:
                with path.open("xb") as f:
                    created = True
                    f.write(data)
                conn.execute(
                    "INSERT INTO students (enrollment_number, name, photo, enrolled_at) VALUES (?, ?, ?, ?)",
                    (enrollment_number, name, data, enrolled_at),
                )
                conn.commit()
            except Exception:
                if created:
                    path.unlink(missing_ok=True)
                raise

    return {
        "enrollment_number": enrollment_number,
        "name": name,
        "enrolled_at": enrolled_at,
        "file": filename,
    }


def fetch_attendance(date_str: str) -> dict:
    """Return attendance records for date_str and total enrolled count."""
    init_db(DB)
    with closing(sqlite3.connect(DB)) as conn:
        rows = conn.execute(
            """
            SELECT Name, EnrollmentNumber, Date, Time
            FROM Attendance
            WHERE Date = ?
            ORDER BY Time DESC, Name ASC
            """,
            (date_str,),
        ).fetchall()
        enrolled_count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    return {
        "date": date_str,
        "enrolled_count": enrolled_count,
        "records": [
            {
                "name": r[0],
                "enrollment_number": r[1],
                "date": r[2],
                "time": r[3],
                "face_url": f"/api/students/{r[1]}/face" if r[1] else "",
            }
            for r in rows
        ],
    }


def fetch_students() -> list[dict]:
    init_db(DB)
    with closing(sqlite3.connect(DB)) as conn:
        rows = conn.execute(
            "SELECT enrollment_number, name, enrolled_at FROM students ORDER BY enrolled_at DESC"
        ).fetchall()
    return [
        {
            "enrollment_number": r[0],
            "name": r[1],
            "enrolled_at": r[2],
            "photo_url": f"/api/students/{r[0]}/photo",
        }
        for r in rows
    ]


def fetch_student_photo(enrollment_number: str) -> bytes | None:
    init_db(DB)
    with closing(sqlite3.connect(DB)) as conn:
        row = conn.execute(
            "SELECT photo FROM students WHERE enrollment_number = ?",
            (enrollment_number,),
        ).fetchone()
    return row[0] if row else None


def crop_face_square(photo: bytes, size: int = 256) -> bytes:
    """Crop a square thumbnail centered on the detected face (or center-crop fallback)."""
    img = cv2.imdecode(np.frombuffer(photo, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return photo
    ih, iw = img.shape[:2]
    crop = None
    try:
        detector = cv2.CascadeClassifier(_find_haar_cascade())
        if not detector.empty():
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(gray, 1.1, 5, minSize=(40, 40))
            if len(faces):
                x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                side = int(max(w, h) * 1.45)
                cx, cy = x + w // 2, y + h // 2
                x1 = max(0, min(iw - side, cx - side // 2))
                y1 = max(0, min(ih - side, cy - side // 2))
                side = min(side, iw - x1, ih - y1)
                crop = img[y1 : y1 + side, x1 : x1 + side]
    except Exception:
        crop = None

    if crop is None or crop.size == 0:
        side = min(iw, ih)
        x1 = (iw - side) // 2
        y1 = (ih - side) // 2
        crop = img[y1 : y1 + side, x1 : x1 + side]

    resized = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", resized, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return encoded.tobytes() if ok else photo


def make_handler(base_prefix: str = "", camera_preview_url: str = "http://127.0.0.1:8001"):
    prefix = base_prefix.rstrip("/")
    preview_base = camera_preview_url.rstrip("/")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _strip_prefix(self, raw_path: str) -> str | None:
            parsed = urlsplit(raw_path)
            path = parsed.path
            if prefix:
                if path == prefix:
                    return "/"
                if path.startswith(prefix + "/"):
                    return path[len(prefix) :]
                return None
            return path

        def _send_bytes(self, status: int, content_type: str, body: bytes, extra_headers=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, payload: dict):
            self._send_bytes(
                status,
                "application/json; charset=utf-8",
                json.dumps(payload).encode("utf-8"),
            )

        def do_GET(self):
            rel = self._strip_prefix(self.path)
            if rel is None:
                self.send_error(404)
                return

            query = parse_qs(urlsplit(self.path).query)

            if rel == "/" or rel == "":
                self._send_bytes(200, "text/html; charset=utf-8", INDEX_HTML.encode("utf-8"))
                return

            if rel == "/api/health":
                self._send_json(200, {"status": "ok", "time": datetime.now().isoformat(timespec="seconds")})
                return

            if rel == "/api/camera/status":
                try:
                    with urlopen(preview_base + "/health", timeout=1.5) as resp:
                        ok = resp.status == 200
                    self._send_json(200 if ok else 503, {"available": ok})
                except (URLError, OSError):
                    self._send_json(
                        503,
                        {
                            "available": False,
                            "error": "Camera service (main.py) is not running. Start main.py on the Raspberry Pi.",
                        },
                    )
                return

            if rel == "/api/camera/stream":
                try:
                    with urlopen(preview_base + "/stream", timeout=5) as upstream:
                        self.send_response(200)
                        self.send_header(
                            "Content-Type",
                            upstream.headers.get("Content-Type", "multipart/x-mixed-replace; boundary=frame"),
                        )
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        while True:
                            chunk = upstream.read(8192)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            self.wfile.flush()
                except (ConnectionError, TimeoutError, BrokenPipeError):
                    return
                except (URLError, OSError):
                    self.send_error(503, "Camera stream unavailable.")
                return

            if rel == "/api/attendance":
                date_str = (query.get("date") or [datetime.now().date().isoformat()])[0]
                self._send_json(200, fetch_attendance(date_str))
                return

            if rel == "/api/attendance/csv":
                date_str = (query.get("date") or [datetime.now().date().isoformat()])[0]
                data = fetch_attendance(date_str)
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(["Name", "Enrollment Number", "Date", "Timestamp"])
                for r in data["records"]:
                    writer.writerow([r["name"], r["enrollment_number"], r["date"], r["time"]])
                self._send_bytes(
                    200,
                    "text/csv; charset=utf-8",
                    buf.getvalue().encode("utf-8"),
                    {"Content-Disposition": f'attachment; filename="attendance-{date_str}.csv"'},
                )
                return

            if rel == "/api/students":
                self._send_json(200, {"students": fetch_students()})
                return

            m = re.fullmatch(r"/api/students/([^/]+)/photo", rel)
            if m:
                photo = fetch_student_photo(unquote(m.group(1)))
                if photo is None:
                    self.send_error(404)
                    return
                self._send_bytes(200, "image/jpeg", photo)
                return

            m = re.fullmatch(r"/api/students/([^/]+)/face", rel)
            if m:
                photo = fetch_student_photo(unquote(m.group(1)))
                if photo is None:
                    self.send_error(404)
                    return
                self._send_bytes(
                    200,
                    "image/jpeg",
                    crop_face_square(photo),
                    {"Cache-Control": "public, max-age=300"},
                )
                return

            self.send_error(404)

        def do_POST(self):
            rel = self._strip_prefix(self.path)
            if rel != "/api/enroll":
                self.close_connection = True
                self.send_error(404)
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                boundary = self.headers.get_param("boundary", header="content-type")
                if self.headers.get_content_type() != "multipart/form-data" or not boundary:
                    raise ValueError("Use the enrollment form.")
                if not re.fullmatch(r"[A-Za-z0-9'()+_,./:=?-]{1,70}", boundary):
                    raise ValueError("Invalid form data.")
                if length < 1 or length > MAX_BODY:
                    raise ValueError("Photo must be under 6 MB.")

                self.connection.settimeout(20)
                body = self.rfile.read(length)
                if len(body) != length:
                    raise ValueError("Incomplete upload.")

                prefix_hdr = (
                    'Content-Type: multipart/form-data; boundary="' + boundary + '"\r\n\r\n'
                ).encode("ascii")
                msg = BytesParser(policy=policy.default).parsebytes(prefix_hdr + body)
                if not msg.is_multipart() or msg.defects:
                    raise ValueError("Invalid form data.")

                fields = {}
                for part in msg.iter_parts():
                    key = part.get_param("name", header="content-disposition")
                    if key not in ("name", "enrollment_number", "photo", "consent") or key in fields:
                        raise ValueError("Invalid form data.")
                    fields[key] = part.get_payload(decode=True)

                if (
                    fields.get("consent") != b"on"
                    or not fields.get("name")
                    or not fields.get("enrollment_number")
                    or not fields.get("photo")
                ):
                    raise ValueError("Name, enrollment number, photo, and consent are required.")

                name = fields["name"].decode("utf-8").strip()
                enrollment_number = fields["enrollment_number"].decode("utf-8").strip()
                student = save_student(name, enrollment_number, fields["photo"])
                self._send_json(
                    201,
                    {
                        "ok": True,
                        "message": f"Enrolled {student['name']} ({student['enrollment_number']}). The camera will recognize you automatically within seconds.",
                        "student": student,
                    },
                )
            except ValueError as error:
                self.close_connection = True
                self._send_json(400, {"ok": False, "error": str(error)})
            except Exception:
                log.exception("POST /api/enroll failed")
                self.close_connection = True
                self._send_json(500, {"ok": False, "error": "Enrollment failed. Please try again."})

    return Handler


def main():
    parser = ArgumentParser(description="Mobile face enrollment & live attendance web app")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--cert", help="Path to TLS certificate PEM")
    parser.add_argument("--key", help="Path to TLS private key PEM")
    parser.add_argument("--token", default="", help="Optional secret URL prefix (or 'random')")
    parser.add_argument(
        "--camera-preview-url",
        default="http://127.0.0.1:8001",
        help="URL of main.py's camera preview server",
    )
    args = parser.parse_args()

    if bool(args.cert) != bool(args.key):
        parser.error("Provide both --cert and --key.")

    context = None
    if args.cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.cert, args.key)

    token = secrets.token_urlsafe(16) if args.token == "random" else args.token.strip("/")
    base_prefix = f"/{token}" if token else ""

    FACES.mkdir(parents=True, exist_ok=True)
    init_db(DB)

    server = ThreadingHTTPServer(
        (args.host, args.port),
        make_handler(base_prefix, args.camera_preview_url),
    )
    server.daemon_threads = True
    if context:
        server.socket = context.wrap_socket(server.socket, server_side=True)

    scheme = "https" if context else "http"
    print(f"{scheme}://{args.host}:{args.port}{base_prefix}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
