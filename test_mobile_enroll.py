"""Smoke & integration tests for mobile enrollment and attendance API."""
from datetime import datetime
import http.client
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlsplit

import cv2
import numpy as np

with tempfile.TemporaryDirectory() as temp:
    temp_path = Path(temp)
    shutil.copy(Path(__file__).with_name("mobile_enroll.py"), temp_path / "mobile_enroll.py")
    shutil.copy(Path(__file__).with_name("web_ui.py"), temp_path / "web_ui.py")

    p = subprocess.Popen(
        [sys.executable, str(temp_path / "mobile_enroll.py"), "--port", "18443"],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        url = p.stdout.readline().strip()
        assert url, "Server did not start"
        parts = urlsplit(url)
        conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=5)

        # 1. Main UI page
        conn.request("GET", "/")
        response = conn.getresponse()
        page = response.read()
        assert response.status == 200
        assert b'enrollment_number' in page and b'capture="user"' in page
        assert b'open-pi-cam-btn' in page and b'/api/camera/stream' in page
        assert b'attendance-toast' in page and b'attendance-face-cards' in page

        # 2. Health & camera status (camera offline -> 503)
        conn.request("GET", "/api/health")
        response = conn.getresponse()
        health = json.loads(response.read())
        assert response.status == 200 and health["status"] == "ok"

        conn.request("GET", "/api/camera/status")
        response = conn.getresponse()
        cam_status = json.loads(response.read())
        assert response.status == 503 and cam_status["available"] is False

        # 3. Invalid upload returns 400 JSON
        body = (
            b'--B\r\nContent-Disposition: form-data; name="name"\r\n\r\nTest Student\r\n'
            b'--B\r\nContent-Disposition: form-data; name="enrollment_number"\r\n\r\n2024CS001\r\n'
            b'--B\r\nContent-Disposition: form-data; name="photo"; filename="x.jpg"\r\n\r\njunk\r\n'
            b'--B\r\nContent-Disposition: form-data; name="consent"\r\n\r\non\r\n--B--\r\n'
        )
        headers = {"Content-Type": "multipart/form-data; boundary=B"}
        conn.request("POST", "/api/enroll", body, headers)
        response = conn.getresponse()
        err_payload = json.loads(response.read())
        assert response.status == 400 and not err_payload["ok"]
        assert "valid image" in err_payload["error"]

        # 4. Attendance & students endpoints
        today = datetime.now().date().isoformat()
        conn.request("GET", f"/api/attendance?date={today}")
        response = conn.getresponse()
        att_payload = json.loads(response.read())
        assert response.status == 200 and att_payload["records"] == []
        assert att_payload["enrolled_count"] == 0

        conn.request("GET", "/api/students")
        response = conn.getresponse()
        stu_payload = json.loads(response.read())
        assert response.status == 200 and stu_payload["students"] == []

        conn.close()
        print("HTTP endpoints and validation passed")
    finally:
        p.terminate()
        p.wait(timeout=5)

import mobile_enroll as app

with tempfile.TemporaryDirectory() as temp:
    app.FACES = Path(temp) / "known_faces"
    app.FACES.mkdir()
    app.DB = Path(temp) / "attendance.db"
    app.init_db(app.DB)

    ok, jpeg = cv2.imencode(".jpg", np.zeros((100, 100, 3), dtype=np.uint8))
    assert ok

    with patch.object(app.cv2, "CascadeClassifier") as classifier:
        classifier.return_value.empty.return_value = False
        classifier.return_value.detectMultiScale.return_value = [(10, 10, 70, 70)]

        saved = app.save_student("Aarav Sharma", "2024CS001", jpeg.tobytes())
        assert saved["file"] == "2024CS001__Aarav_Sharma.jpg"
        assert (app.FACES / "2024CS001__Aarav_Sharma.jpg").is_file()

        with app.closing(sqlite3.connect(app.DB)) as db:
            row = db.execute(
                "SELECT enrollment_number, name, photo FROM students"
            ).fetchone()
            assert row[0] == "2024CS001" and row[1] == "Aarav Sharma"
            assert row[2] == (app.FACES / "2024CS001__Aarav_Sharma.jpg").read_bytes()

        with TestCase().assertRaises(ValueError):
            app.save_student("Another Name", "2024cs001", jpeg.tobytes())

        today = datetime.now().date().isoformat()
        with app.closing(sqlite3.connect(app.DB)) as db, db:
            db.execute(
                "INSERT INTO Attendance (Name, EnrollmentNumber, Date, Time) VALUES (?, ?, ?, ?)",
                ("Aarav Sharma", "2024CS001", today, "09:15:30"),
            )

        att = app.fetch_attendance(today)
        assert att["enrolled_count"] == 1
        assert len(att["records"]) == 1
        assert att["records"][0]["time"] == "09:15:30"
        assert att["records"][0]["enrollment_number"] == "2024CS001"
        assert att["records"][0]["face_url"] == "/api/students/2024CS001/face"

        cropped = app.crop_face_square(jpeg.tobytes(), size=128)
        decoded = cv2.imdecode(np.frombuffer(cropped, np.uint8), cv2.IMREAD_COLOR)
        assert decoded is not None and decoded.shape[:2] == (128, 128)

print("Synthetic enrollment, duplicate ID check, and attendance API passed")
