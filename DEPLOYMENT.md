# Deployment Guide — Raspberry Pi + Mobile Web App

This guide walks you through running the **Smart Attendance System** locally for testing and deploying it on a **Raspberry Pi with a Pi Camera Module** plus **HTTPS access for mobile phones**.

---

## Architecture Overview

```text
[Student Mobile Phone] ──HTTPS──▶ [mobile_enroll.py :8000] ──▶ known_faces/ + attendance.db
                                                                       │ (auto-reloads every 2s)
[Raspberry Pi Camera]  ────────▶ [main.py --camera picamera2] ─────────┘
                                         │
                                         ▼
                            Marks Attendance + Timestamp
                            in attendance.db & attendance.xlsx
```

- **`mobile_enroll.py`** (+ `web_ui.py`): Serves the mobile-first web app for face enrollment (`Name`, `Enrollment Number`, live camera photo) and displays live attendance records with timestamps.
- **`main.py`**: Runs on the Raspberry Pi, reads frames from the Pi Camera Module (`--camera picamera2`), automatically reloads `known_faces/` whenever a new student enrolls (no restart needed), and logs attendance with timestamps to `attendance.db` and `attendance.xlsx`.

---

## 1. Local Test on Windows / PC

From the `AttendanceSystem/` folder:

```powershell
# 1. Start the web app
.\.venv\Scripts\python.exe mobile_enroll.py --port 8000
```

Open **http://127.0.0.1:8000/** in your browser:
- `127.0.0.1` is treated as a secure context by browsers, so the live camera preview works immediately.
- In a second terminal (with full `requirements.txt` installed on Python 3.10–3.12), run:
  ```powershell
  python main.py
  ```

---

## 2. Raspberry Pi Setup (Camera + Web Server)

### A. Install system packages (Raspberry Pi OS Bookworm / Bullseye)

```bash
sudo apt update
sudo apt install -y python3-venv python3-picamera2 python3-opencv
```

### B. Clone & create virtual environment

Use `--system-site-packages` so the venv can access `picamera2`:

```bash
cd ~
git clone <your-repo-url> AttendanceSystem
cd AttendanceSystem
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
```

*(Note: On Raspberry Pi OS 64-bit, Python 3.11 is recommended for TensorFlow/DeepFace compatibility.)*

### C. Test both processes manually

Terminal 1 (Web UI & API):
```bash
source .venv/bin/activate
python mobile_enroll.py --host 0.0.0.0 --port 8000
```

Terminal 2 (Pi Camera Recognition):
```bash
source .venv/bin/activate
python main.py --camera picamera2 --headless
```

---

## 3. Public HTTPS Deployment (Recommended: Cloudflare Tunnel)

Mobile browsers **block live `getUserMedia` camera access on plain `http://` LAN IPs**.
Using **Cloudflare Tunnel (`cloudflared`)** gives you an instant, free `https://...` URL with zero router port-forwarding.

### Quick Start (Temporary HTTPS URL)

```bash
# Install cloudflared on Raspberry Pi (ARM64)
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64 -o cloudflared
chmod +x cloudflared
sudo mv cloudflared /usr/local/bin/

# Expose port 8000 over HTTPS
cloudflared tunnel --url http://127.0.0.1:8000
```

Cloudflare prints a public URL like `https://random-words.trycloudflare.com`.
Students can open that link on any phone (Wi-Fi or mobile data), use their phone camera to enroll, and immediately walk in front of the Raspberry Pi camera!

### Permanent Custom Domain (Production)
1. Add a free domain to Cloudflare.
2. Run `cloudflared tunnel login` and `cloudflared tunnel create attendance`.
3. Route DNS (`cloudflared tunnel route dns attendance attendance.yourdomain.com`) and run it as a service (`sudo cloudflared service install`).

---

## 4. Offline / Local Wi-Fi HTTPS (Without Internet)

If your classroom has no internet, generate a locally trusted certificate with `mkcert` (or OpenSSL) and pass `--cert` and `--key`:

```bash
python mobile_enroll.py --host 0.0.0.0 --port 8443 --cert cert.pem --key key.pem
```

Note: If you open plain `http://<pi-ip>:8000` on a phone without HTTPS, the web UI automatically falls back to the **Take / Choose Photo** button (`<input type="file" capture="user">`) so enrollment still works.

---

## 5. Auto-Start on Boot (`systemd`)

Create `/etc/systemd/system/attendance-web.service`:

```ini
[Unit]
Description=Attendance Web Enrollment & Live Log
After=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/AttendanceSystem
ExecStart=/home/pi/AttendanceSystem/.venv/bin/python mobile_enroll.py --host 0.0.0.0 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

Create `/etc/systemd/system/attendance-camera.service`:

```ini
[Unit]
Description=Attendance Pi Camera Recognition
After=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/AttendanceSystem
ExecStart=/home/pi/AttendanceSystem/.venv/bin/python main.py --camera picamera2 --headless
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable and start both:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now attendance-web attendance-camera
sudo systemctl status attendance-web attendance-camera
```
