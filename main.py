import argparse
import logging
import os
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Condition, Thread

# Reduce verbose TensorFlow/absl startup logging from DeepFace dependencies.
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("ABSL_LOG_LEVEL", "2")

import cv2
import mediapipe as mp
import numpy as np
from openpyxl import Workbook, load_workbook

from deepface import DeepFace

try:
    import winerror
    from pywintypes import com_error
    from win32com import client as excel_com
except ImportError:
    excel_com = None

# ──────────────────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────────────────
KNOWN_FACES_DIR      = "known_faces"
DB_PATH              = "attendance.db"
EXCEL_PATH           = "attendance.xlsx"
MODEL_NAME           = "Facenet"
MIN_DETECTION_CONF   = 0.6
RECOGNITION_THRESHOLD = 10.0   # L2 distance; smaller = stricter match
FACE_PADDING         = 20      # pixels to expand detected bounding box
EXCEL_RETRY_INTERVAL = 5.0
FACES_RELOAD_INTERVAL = 2.0
ATTENDANCE_HEADERS   = ("Name", "Enrollment No.", "Date", "Time")
EXCEL_UP             = -4162  # xlUp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────
# Attendance storage
# ──────────────────────────────────────────────────────────
def setup_database(db_path: str) -> None:
    """Creates or migrates the Attendance table if needed."""
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cols = [row[1] for row in conn.execute("PRAGMA table_info(Attendance)").fetchall()]
        if not cols:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS Attendance (
                    Name TEXT NOT NULL,
                    EnrollmentNumber TEXT NOT NULL DEFAULT '',
                    Date TEXT NOT NULL,
                    Time TEXT NOT NULL,
                    UNIQUE(Name, EnrollmentNumber, Date)
                )
            """)
        elif "EnrollmentNumber" not in cols:
            conn.execute(
                "ALTER TABLE Attendance ADD COLUMN EnrollmentNumber TEXT NOT NULL DEFAULT ''"
            )


def missing_excel_rows(rows, records):
    seen = {
        (row[0], row[1] or "")
        for row in rows
        if row[0] is not None and row[:4] != ATTENDANCE_HEADERS
    }
    return [record for record in records if (record[0], record[1]) not in seen]


def find_open_workbook(application, path: Path):
    try:
        for workbook in application.Workbooks:
            if Path(workbook.FullName) == path:
                return workbook
    except com_error as exc:
        if exc.hresult not in (
            winerror.CO_E_OBJNOTCONNECTED,
            winerror.RPC_E_DISCONNECTED,
            winerror.RPC_E_SERVER_DIED,
            winerror.RPC_E_SERVER_DIED_DNE,
            winerror.HRESULT_FROM_WIN32(winerror.RPC_S_SERVER_UNAVAILABLE),
        ):
            raise
    return None


def open_live_excel(path: Path):
    if excel_com is None:
        return None

    try:
        try:
            application = excel_com.GetActiveObject("Excel.Application")
        except com_error:
            application = excel_com.DispatchEx("Excel.Application")

        workbook = find_open_workbook(application, path)
        if workbook is None:
            workbook = application.Workbooks.Open(
                str(path), UpdateLinks=0, ReadOnly=False, IgnoreReadOnlyRecommended=True
            )
        workbook.Activate()
        application.Visible = True
        if workbook.ReadOnly:
            log.warning("%s is open read-only. Close that copy and restart the app for live Excel updates.", path.name)
        return application
    except com_error as exc:
        log.warning("Live Excel view unavailable for %s: %s", path.name, exc)
        return None


def sync_open_workbook(workbook, by_date, today: str, select_today: bool) -> None:
    sheets = {sheet.Name: sheet for sheet in workbook.Worksheets}
    for date, records in by_date.items():
        sheet = sheets.get(date)
        if sheet is None:
            sheet = workbook.Worksheets.Add(After=workbook.Worksheets(workbook.Worksheets.Count))
            sheet.Name = date
            sheets[date] = sheet

        last_row = sheet.Cells(sheet.Rows.Count, 1).End(EXCEL_UP).Row
        rows = sheet.Range(f"A1:D{last_row}").Value2
        additions = missing_excel_rows(rows, records)
        if rows == ((None, None, None, None),):
            last_row = 0
            additions.insert(0, ATTENDANCE_HEADERS)

        if additions:
            target = sheet.Range(f"A{last_row + 1}:D{last_row + len(additions)}")
            target.NumberFormat = "@"
            target.Value2 = tuple(additions)

    if select_today and workbook.ActiveSheet.Name != today:
        sheets[today].Activate()
    if not workbook.Saved or select_today:
        workbook.Save()


def sync_excel(
    db_path: str, excel_path: Path, today: str, open_workbook=None, select_today: bool = False
) -> None:
    """Add missing SQLite entries to the workbook and select today's sheet."""
    with closing(sqlite3.connect(db_path)) as conn, conn:
        # Serialize workbook changes between app instances using this database.
        conn.execute("BEGIN IMMEDIATE")
        by_date: dict[str, list[tuple[str, str, str, str]]] = {today: []}
        for name, enrollment_number, date, marked_at in conn.execute(
            "SELECT Name, EnrollmentNumber, Date, Time FROM Attendance ORDER BY Date, Time, Name"
        ):
            by_date.setdefault(date, []).append((name, enrollment_number or "", date, marked_at))

        if open_workbook is not None and not open_workbook.ReadOnly:
            sync_open_workbook(open_workbook, by_date, today, select_today)
            return

        if excel_path.exists():
            workbook = load_workbook(excel_path)
        else:
            workbook = Workbook()
            workbook.remove(workbook.active)
        with closing(workbook):
            changed = False
            for date, records in by_date.items():
                sheet = workbook[date] if date in workbook.sheetnames else workbook.create_sheet(date)
                rows = list(sheet.iter_rows(max_col=4, values_only=True))
                if not any(any(value is not None for value in row) for row in rows):
                    for column, header in enumerate(ATTENDANCE_HEADERS, start=1):
                        sheet.cell(row=1, column=column, value=header)
                    changed = True

                # Some existing sheets have attendance data in the first row.
                for record in missing_excel_rows(rows, records):
                    sheet.append(record)
                    changed = True

            if workbook.active != workbook[today]:
                workbook.active = workbook[today]
                changed = True

            if changed:
                with NamedTemporaryFile(dir=excel_path.parent, suffix=".xlsx", delete=False) as file:
                    temporary_path = Path(file.name)
                try:
                    workbook.save(temporary_path)
                    temporary_path.replace(excel_path)
                finally:
                    temporary_path.unlink(missing_ok=True)


def open_attendance_workbook(excel_path: Path) -> None:
    """Show the workbook using the desktop's spreadsheet app."""
    try:
        if sys.platform == "win32":
            try:
                os.startfile("excel.exe", arguments=f'/r "{excel_path}"')
            except FileNotFoundError:
                os.startfile(excel_path)
        else:
            opener = "open" if sys.platform == "darwin" else "xdg-open"
            subprocess.Popen([opener, str(excel_path)])
    except OSError as exc:
        log.warning("Could not open %s automatically: %s", excel_path, exc)


class AttendanceLog:
    def __init__(self, db_path: str, excel_path: str, *, show_workbook: bool = True):
        self.db_path = db_path
        self.excel_path = Path(excel_path).resolve()
        self.date = ""
        self.recorded_today: set[tuple[str, str]] = set()
        self.excel_pending = False
        self.retry_at = 0.0
        self.show_workbook = show_workbook
        self.opened_workbook = False
        self.live_excel = None
        self.synced_date = ""
        setup_database(db_path)
        self.update(set(), datetime.now())

    def update(self, people: set[tuple[str, str]], now: datetime) -> None:
        date = now.date().isoformat()
        if date != self.date:
            self.date = date
            self.recorded_today.clear()
            self.excel_pending = True

        new_people = people - self.recorded_today
        if new_people:
            marked_at = now.strftime("%H:%M:%S")
            inserted = []
            try:
                with closing(sqlite3.connect(self.db_path)) as conn, conn:
                    for name, enrollment_number in sorted(new_people):
                        result = conn.execute(
                            "INSERT INTO Attendance (Name, EnrollmentNumber, Date, Time) VALUES (?, ?, ?, ?) "
                            "ON CONFLICT DO NOTHING",
                            (name, enrollment_number, date, marked_at),
                        )
                        if result.rowcount:
                            inserted.append((name, enrollment_number))
            except sqlite3.Error as exc:
                log.error("Could not record attendance: %s", exc)
            else:
                self.recorded_today.update(new_people)
                for name, enrollment_number in inserted:
                    label = f"{name} ({enrollment_number})" if enrollment_number else name
                    log.info("Attendance marked — %s at %s", label, marked_at)
                for name, enrollment_number in sorted(new_people.difference(inserted)):
                    label = f"{name} ({enrollment_number})" if enrollment_number else name
                    log.info("Attendance already marked today — %s", label)
                self.excel_pending |= bool(inserted)

        if self.excel_pending and time.monotonic() >= self.retry_at:
            self.flush_excel()

    def flush_excel(self) -> None:
        if not self.excel_pending:
            return
        workbook_exists = self.excel_path.exists()
        if self.show_workbook and not self.opened_workbook and workbook_exists:
            self.live_excel = open_live_excel(self.excel_path)
            self.opened_workbook = self.live_excel is not None

        try:
            workbook = None
            if self.live_excel is not None:
                workbook = find_open_workbook(self.live_excel, self.excel_path)
                if workbook is None:
                    self.live_excel = None
            sync_excel(self.db_path, self.excel_path, self.date, workbook, self.synced_date != self.date)
        except Exception as exc:
            if not self.retry_at:
                log.warning("Could not save %s. Pending SQLite records will be retried: %s", self.excel_path, exc)
            self.retry_at = time.monotonic() + EXCEL_RETRY_INTERVAL
        else:
            self.excel_pending = False
            self.retry_at = 0.0
            self.synced_date = self.date
            log.info("Excel is up to date — %s", self.date)
            if self.show_workbook and not self.opened_workbook:
                self.opened_workbook = True
                if not workbook_exists:
                    self.live_excel = open_live_excel(self.excel_path)
                if self.live_excel is None:
                    open_attendance_workbook(self.excel_path)


# ──────────────────────────────────────────────────────────
# Known-face loader
# ──────────────────────────────────────────────────────────
def known_faces_snapshot(known_faces_dir: str) -> tuple[tuple[str, int, int], ...]:
    """Return a lightweight snapshot of known_faces_dir to detect new enrollments."""
    if not os.path.exists(known_faces_dir):
        return ()
    valid_exts = {".jpg", ".jpeg", ".png"}
    items = []
    for entry in os.scandir(known_faces_dir):
        if entry.is_file() and os.path.splitext(entry.name)[1].lower() in valid_exts:
            stat = entry.stat()
            items.append((entry.name, stat.st_mtime_ns, stat.st_size))
    return tuple(sorted(items))


def parse_known_face_filename(stem: str) -> tuple[str, str]:
    """Parse '<enrollment_number>__<name>' or legacy '<name>' into (display_name, enrollment_number)."""
    if "__" in stem:
        enrollment_number, raw_name = stem.split("__", 1)
        return raw_name.replace("_", " "), enrollment_number
    return stem.replace("_", " "), ""


def load_known_faces(known_faces_dir: str) -> tuple[np.ndarray, list[tuple[str, str]]]:
    """
    Extracts FaceNet embeddings for every image in known_faces_dir.

    Returns:
        embeddings:   float32 array of shape (N, 128)
        known_people: list of N (display_name, enrollment_number) tuples
    """
    if not os.path.exists(known_faces_dir):
        os.makedirs(known_faces_dir)
        log.warning("Created '%s'. Add face images or enroll via mobile.", known_faces_dir)
        return np.empty((0, 128), dtype=np.float32), []

    embeddings, known_people = [], []
    valid_exts = {".jpg", ".jpeg", ".png"}

    for filename in sorted(os.listdir(known_faces_dir)):
        ext = os.path.splitext(filename)[1].lower()
        if ext not in valid_exts:
            continue

        filepath = os.path.join(known_faces_dir, filename)
        display_name, enrollment_number = parse_known_face_filename(os.path.splitext(filename)[0])

        try:
            result = DeepFace.represent(
                img_path=filepath,
                model_name=MODEL_NAME,
                enforce_detection=False,
            )
            embeddings.append(np.array(result[0]["embedding"], dtype=np.float32))
            known_people.append((display_name, enrollment_number))
            label = f"{display_name} ({enrollment_number})" if enrollment_number else display_name
            log.info("Loaded face: %s", label)
        except Exception as exc:
            log.warning("Skipping '%s' — %s", filename, exc)

    if not embeddings:
        return np.empty((0, 128), dtype=np.float32), []

    return np.stack(embeddings), known_people  # shape: (N, 128)


# ──────────────────────────────────────────────────────────
# Face recognition
# ──────────────────────────────────────────────────────────
UNKNOWN_PERSON = ("Unknown", "")


def recognize_faces(
    crops: list[np.ndarray], known_embeddings: np.ndarray, known_people: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """Match the crops from one frame in one FaceNet inference call."""
    if not crops or not known_people:
        return [UNKNOWN_PERSON] * len(crops)

    try:
        results = DeepFace.represent(
            img_path=crops,
            model_name=MODEL_NAME,
            enforce_detection=False,
            max_faces=1,
        )
    except Exception as exc:
        log.debug("Face recognition failed: %s", exc)
        return [UNKNOWN_PERSON] * len(crops)

    # Older DeepFace releases flatten a one-image batch. Newer ones keep it nested.
    if len(crops) == 1 and results and isinstance(results[0], dict):
        results = [results]

    identities = [UNKNOWN_PERSON] * len(crops)
    if len(results) != len(crops):
        log.warning("DeepFace returned %d results for %d crops", len(results), len(crops))
        return identities

    for index, face in enumerate(results):
        if not face:
            continue
        embedding = np.asarray(face[0]["embedding"], dtype=np.float32)
        distances = np.linalg.norm(known_embeddings - embedding, axis=1)
        best = int(np.argmin(distances))
        if distances[best] < RECOGNITION_THRESHOLD:
            identities[index] = known_people[best]
    return identities


# ──────────────────────────────────────────────────────────
# Main loop
# ──────────────────────────────────────────────────────────
@contextmanager
def camera_reader(camera: str):
    """Provide a BGR frame reader and close the camera on exit."""
    if camera == "picamera2":
        try:
            from picamera2 import Picamera2
        except ImportError as exc:
            raise RuntimeError(
                "Install python3-picamera2 with apt and create the virtual environment "
                "with --system-site-packages."
            ) from exc

        with closing(Picamera2()) as cap:
            # Picamera2 RGB888 uses BGR byte order for OpenCV.
            config = cap.create_preview_configuration(main={"size": (640, 480), "format": "RGB888"})
            cap.configure(config)
            cap.start()
            yield lambda: (True, cap.capture_array())
        return

    cap = cv2.VideoCapture(0)
    try:
        yield cap.read if cap.isOpened() else None
    finally:
        cap.release()


@contextmanager
def browser_preview(port: int = 8001):
    """Serve the latest annotated camera frame to the web UI or SSH-forwarded browser."""
    page = b"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Attendance Camera</title>
<style>
body{background:#101923;color:#f0f5fa;font:1rem system-ui;margin:0}
main{max-width:960px;margin:4rem auto;padding:0 1.25rem}
h1{font-size:clamp(1.5rem,5vw,2.5rem)}
img{display:block;width:100%;aspect-ratio:4/3;object-fit:contain;background:#05090e;
border:1px solid #42566b;border-radius:12px}
</style>
<main><h1>Attendance camera</h1><img src="/stream" alt="Live attendance camera feed"></main>
</html>"""
    frames = Condition()
    latest = b""
    viewers = 0
    published = 0
    measured_at = time.monotonic()
    stopped = False

    class PreviewHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            nonlocal viewers
            if self.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
                return
            if self.path == "/health":
                body = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path != "/stream":
                self.send_error(404)
                return

            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            previous = None
            with frames:
                viewers += 1
            try:
                while True:
                    with frames:
                        frames.wait_for(lambda: stopped or (latest and latest is not previous))
                        if stopped:
                            return
                        previous = latest
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(previous)).encode("ascii") + b"\r\n\r\n" + previous + b"\r\n"
                    )
            except (ConnectionError, TimeoutError):
                return
            finally:
                with frames:
                    viewers -= 1

    def publish(frame):
        nonlocal latest, published, measured_at
        now = time.monotonic()
        with frames:
            if not viewers:
                published = 0
                measured_at = now
                return
        success, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 72])
        if success:
            with frames:
                latest = jpeg.tobytes()
                frames.notify_all()
            published += 1
            elapsed = now - measured_at
            if elapsed >= 5:
                log.info("Preview encoding rate: %.1f FPS", published / elapsed)
                published = 0
                measured_at = now

    with ThreadingHTTPServer(("127.0.0.1", port), PreviewHandler) as server:
        server.daemon_threads = True
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        log.info("Browser preview ready on http://127.0.0.1:%d", port)
        try:
            yield publish
        finally:
            with frames:
                stopped = True
                frames.notify_all()
            server.shutdown()
            worker.join()


def analyze_frame(frame, face_detector, use_mediapipe_solutions, known_embeddings, known_people):
    """Detect and identify faces from the same unannotated camera frame."""
    ih, iw = frame.shape[:2]
    boxes: list[tuple[int, int, int, int]] = []

    if use_mediapipe_solutions:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        detections = face_detector.process(rgb).detections or []
        for detection in detections:
            bbox = detection.location_data.relative_bounding_box
            x = max(0, int(bbox.xmin * iw) - FACE_PADDING)
            y = max(0, int(bbox.ymin * ih) - FACE_PADDING)
            w = min(iw - x, int(bbox.width * iw) + 2 * FACE_PADDING)
            h = min(ih - y, int(bbox.height * ih) + 2 * FACE_PADDING)
            boxes.append((x, y, w, h))
    else:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_detector.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(60, 60),
        )
        for (fx, fy, fw, fh) in faces:
            x = max(0, int(fx) - FACE_PADDING)
            y = max(0, int(fy) - FACE_PADDING)
            w = min(iw - x, int(fw) + 2 * FACE_PADDING)
            h = min(ih - y, int(fh) + 2 * FACE_PADDING)
            boxes.append((x, y, w, h))

    boxes = [(x, y, w, h) for x, y, w, h in boxes if w > 0 and h > 0]
    crops = [frame[y : y + h, x : x + w] for x, y, w, h in boxes]
    identities = recognize_faces(crops, known_embeddings, known_people)
    return boxes, identities


def run(
    camera: str = "opencv",
    headless: bool = False,
    web_preview: bool = True,
    preview_port: int = 8001,
) -> None:
    attendance = AttendanceLog(DB_PATH, EXCEL_PATH, show_workbook=not headless)

    log.info("Extracting embeddings from known faces…")
    faces_snapshot = known_faces_snapshot(KNOWN_FACES_DIR)
    known_embeddings, known_people = load_known_faces(KNOWN_FACES_DIR)
    log.info("Loaded %d known face(s).", len(known_people))

    use_mediapipe_solutions = hasattr(mp, "solutions") and hasattr(mp.solutions, "face_detection")
    if use_mediapipe_solutions:
        mp_face_detection = mp.solutions.face_detection
        face_detector = mp_face_detection.FaceDetection(
            min_detection_confidence=MIN_DETECTION_CONF
        )
        log.info("Using MediaPipe face detection backend.")
    else:
        # Fallback for mediapipe builds that do not expose mp.solutions.
        cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        face_detector = cv2.CascadeClassifier(cascade_path)
        if face_detector.empty():
            raise RuntimeError("Could not load OpenCV Haar Cascade for face detection.")
        log.warning("MediaPipe solutions API not available; using OpenCV Haar Cascade fallback.")

    pending = None
    reload_pending = None
    boxes, identities = [], []
    next_sample = overlay_deadline = 0.0
    next_faces_check = time.monotonic() + FACES_RELOAD_INTERVAL
    try:
        with ExitStack() as resources:
            analysis = resources.enter_context(ThreadPoolExecutor(max_workers=1))
            reloader = resources.enter_context(ThreadPoolExecutor(max_workers=1))
            read_frame = resources.enter_context(camera_reader(camera))
            if read_frame is None:
                log.error("Could not open webcam.")
                return
            publish = resources.enter_context(browser_preview(preview_port)) if web_preview else None
            exit_key = "Ctrl+C" if headless else "q in the preview window or Ctrl+C"
            log.info("Camera started. Press %s to quit.", exit_key)
            while True:
                ok, frame = read_frame()
                if not ok:
                    log.warning("Failed to read frame — retrying.")
                    continue

                now = time.monotonic()
                if reload_pending is not None and reload_pending.done():
                    try:
                        known_embeddings, known_people = reload_pending.result()
                        log.info("Reloaded known faces: %d total.", len(known_people))
                    except Exception as exc:
                        log.warning("Failed to reload known faces: %s", exc)
                    reload_pending = None

                if reload_pending is None and now >= next_faces_check:
                    next_faces_check = now + FACES_RELOAD_INTERVAL
                    current_snapshot = known_faces_snapshot(KNOWN_FACES_DIR)
                    if current_snapshot != faces_snapshot:
                        faces_snapshot = current_snapshot
                        log.info("Detected change in '%s' — reloading faces…", KNOWN_FACES_DIR)
                        reload_pending = reloader.submit(load_known_faces, KNOWN_FACES_DIR)

                if pending is not None and pending.done():
                    boxes, identities = pending.result()
                    pending = None
                    recognized = {p for p in identities if p != UNKNOWN_PERSON}
                    attendance.update(recognized, captured_at)
                    overlay_deadline = sampled_at + 1.5

                if pending is None and now >= next_sample:
                    captured_at = datetime.now()
                    sampled_at = now
                    # Keep only one inference in flight. Never queue old camera frames.
                    pending = analysis.submit(
                        analyze_frame, frame.copy(), face_detector, use_mediapipe_solutions,
                        known_embeddings, known_people,
                    )
                    next_sample = now + 0.15

                if now > overlay_deadline:
                    boxes = []
                    identities = []

                if headless and publish is None:
                    continue

                for (x, y, w, h), (name, enrollment_number) in zip(boxes, identities):
                    is_known = (name, enrollment_number) != UNKNOWN_PERSON
                    color = (0, 200, 0) if is_known else (0, 0, 220)
                    label = f"{name} ({enrollment_number})" if enrollment_number else name

                    cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
                    cv2.putText(
                        frame, label, (x, y - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.85, color, 2,
                    )

                if publish is not None:
                    publish(frame)
                if headless:
                    continue
                cv2.imshow("Attendance System  |  q = quit", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

    except KeyboardInterrupt:
        log.info("Stopped by user.")
    finally:
        # Guaranteed cleanup even if an exception occurs
        if use_mediapipe_solutions:
            face_detector.close()
        if not headless:
            cv2.destroyAllWindows()
        # The executor has finished the last sampled frame, even on Ctrl+C.
        if pending is not None and not pending.cancelled() and pending.exception() is None:
            _, identities = pending.result()
            attendance.update({p for p in identities if p != UNKNOWN_PERSON}, captured_at)
        attendance.flush_excel()
        log.info("System shut down cleanly.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the attendance camera.")
    parser.add_argument("--camera", choices=("opencv", "picamera2"), default="opencv")
    parser.add_argument("--headless", action="store_true", help="Run without opening any windows.")
    parser.add_argument("--web-preview", action="store_true", default=True, help="Serve the camera preview on localhost:8001 (default).")
    parser.add_argument("--no-web-preview", action="store_false", dest="web_preview", help="Disable the built-in camera preview server.")
    parser.add_argument("--preview-port", type=int, default=8001, help="Port for the camera preview stream (default: 8001).")
    args = parser.parse_args()
    run(camera=args.camera, headless=args.headless, web_preview=args.web_preview, preview_port=args.preview_port)
