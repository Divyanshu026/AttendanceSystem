# 📸 Real-Time Face Recognition Attendance System

A real-time attendance system that uses your webcam to detect and recognize multiple faces simultaneously, then automatically logs attendance to both a **SQLite database** and an **Excel workbook**.

---

## ✨ Features

- **Multi-face detection** — Detects and recognizes all faces in the camera frame at the same time
- **Batched recognition** — Processes all face crops from a camera frame in one FaceNet inference call
- **Dual storage** — Records attendance in both SQLite (`attendance.db`) and Excel (`attendance.xlsx`)
- **Per-day Excel sheets** — The app prepares today's sheet and opens the workbook at launch
- **Duplicate prevention** — Each person is logged once per day, including across app restarts
- **Live visual feedback** — Bounding boxes color-coded by recognition state:

| Box Color | Label Example | Meaning |
|-----------|---------------|---------|
| 🔴 Red | `Unknown` | Face not matched to any known person |
| 🟢 Green | `John` | Face matched to a known person |

---

## 🛠️ Prerequisites

- **Python 3.10+**
- A working **webcam**
- Windows / macOS / Linux

---

## 🚀 Getting Started

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd AttendanceSystem
```

### 2. Create a virtual environment (recommended)

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Add known faces

Place **one clear photo per person** in the `known_faces/` directory. The filename (without extension) becomes the person's name:

```
known_faces/
├── John_Doe.jpg
├── Jane_Smith.png
└── Alex.jpeg
```

> **Tip:** Use well-lit, front-facing photos with a single face for best results.

### 5. Run the system

```bash
python main.py
```

Press **`q`** to quit.

On Windows with Microsoft Excel installed, the app opens the workbook at startup and adds new attendance rows directly to the displayed sheet. If live Excel updates are unavailable, the app writes to the workbook file, and you can reopen it to see saved rows. If the workbook is locked, the app saves attendance in SQLite and retries the Excel update.

---

## ⚙️ Configuration

All tunable parameters are at the top of `main.py`:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `KNOWN_FACES_DIR` | `known_faces` | Directory containing reference face images |
| `DB_PATH` | `attendance.db` | SQLite database file path |
| `EXCEL_PATH` | `attendance.xlsx` | Excel workbook file path |
| `MODEL_NAME` | `Facenet` | DeepFace model used for embeddings |
| `MIN_DETECTION_CONF` | `0.6` | Minimum face detection confidence (0–1) |
| `RECOGNITION_THRESHOLD` | `10.0` | Max L2 distance for a match (lower = stricter) |
| `FACE_PADDING` | `20` | Pixels to expand the detected bounding box |
| `EXCEL_RETRY_INTERVAL` | `5.0` | Seconds between Excel save retries |

### Tuning Tips

- **Too many false positives?** Lower `RECOGNITION_THRESHOLD` (e.g. `5.0`)
- **Faces not being detected?** Lower `MIN_DETECTION_CONF` (e.g. `0.4`)

---

## 📁 Project Structure

```
AttendanceSystem/
├── main.py              # Application entry point & all logic
├── requirements.txt     # Python dependencies
├── known_faces/         # Reference photos (one per person)
│   ├── Person_Name.jpg
│   └── ...
├── attendance.db        # SQLite database (auto-created)
├── attendance.xlsx      # Excel workbook (auto-created)
└── README.md            # This file
```

---

## 🏗️ Architecture

```text
Webcam -> face detection -> FaceNet batch -> SQLite -> Excel
```

SQLite keeps the first attendance record for each person per day. The Excel export fills in missing records from SQLite, including entries that could not be saved to Excel during a previous run.

---

## 📋 Dependencies

| Package | Purpose |
|---------|---------|
| `opencv-python` | Webcam capture & frame rendering |
| `mediapipe` | Real-time face detection |
| `deepface` | Face embedding extraction (FaceNet model) |
| `tensorflow` | Backend for DeepFace |
| `tf-keras` | Keras API for TensorFlow |
| `numpy` | Numerical operations on embeddings |
| `openpyxl` | Excel workbook read/write |

---

## 📄 License

This project is for educational purposes.
