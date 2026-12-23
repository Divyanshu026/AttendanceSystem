"""Modern mobile-first web UI for student face enrollment and live attendance."""

INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>Smart Attendance — Enrollment &amp; Live Log</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #0a0a0a;
      --surface: #171717;
      --surface-2: #262626;
      --border: #333;
      --text: #fafafa;
      --muted: #b4b4b4;
      --success: #6ee7af;
      --gap: clamp(16px, 2vw, 28px);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font: 14px/1.5 "Segoe UI", system-ui, sans-serif;
      overflow-wrap: anywhere;
    }
    .dots, .dots::after {
      position: fixed;
      inset: 0;
      pointer-events: none;
      background: radial-gradient(circle, #ffffff24 1px, transparent 1.5px) 0 0 / 20px 20px;
    }
    .dots { z-index: -1; }
    @media (prefers-reduced-motion: no-preference) {
      @supports (mask-image: radial-gradient(white, transparent)) {
        .dots::after {
          content: "";
          background-image: radial-gradient(circle, #d6eaff88 1px, #a9cfff26 2px, transparent 6px);
          mask-image: radial-gradient(180px at var(--spot, -200px -200px), black, transparent);
          opacity: 0;
          transition: opacity 180ms;
        }
        .dots.lit::after { opacity: 1; }
      }
    }
    button, input { font: inherit; color: inherit; }
    button, a, .consent-row { cursor: pointer; }
    :focus-visible { outline: 2px solid var(--text); outline-offset: 3px; }
    svg {
      width: 18px;
      height: 18px;
      flex: none;
      fill: none;
      stroke: currentColor;
      stroke-width: 1.7;
      stroke-linejoin: round;
      stroke-linecap: round;
    }
    .hidden { display: none !important; }
    .panel, .alert { display: none; }
    .panel.active, .alert.show { display: block; }
    .app-shell { margin-left: 240px; }
    .sidebar {
      position: fixed;
      inset: 0 auto 0 0;
      width: 240px;
      background: var(--surface);
      border-right: 1px solid var(--border);
      overflow: auto;
    }
    .brand, .topbar, .btn, .tab-btn, .live-pill, .toast, h3, .modal-header {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .brand, .topbar {
      min-height: 60px;
      border-bottom: 1px solid var(--border);
      font-size: 16px;
      font-weight: 600;
      padding: 10px 18px;
    }
    .brand svg { width: 24px; height: 24px; }
    .topbar, .modal-header { justify-content: space-between; }
    .topbar { padding-inline: var(--gap); }
    nav { display: grid; gap: 4px; padding: 20px 12px; }
    .tab-btn {
      text-align: left;
      background: transparent;
      border: 0;
      border-radius: 8px;
      padding: 10px 12px;
      color: var(--muted);
      font-weight: 500;
    }
    .tab-btn.active, .tab-btn:hover, .btn-secondary:hover {
      background: var(--surface-2);
      color: var(--text);
    }
    .live-pill { color: var(--muted); font-size: 13px; margin: 12px 24px; }
    .live-dot, .toast-dot {
      width: 7px;
      height: 7px;
      flex: none;
      border-radius: 50%;
      background: var(--success);
    }
    .panel { padding: var(--gap); max-width: 1320px; margin: auto; }
    .card, .stat-card, .modal-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 15px;
      padding: var(--gap);
      min-width: 0;
    }
    h1, h2, h3, p { margin: 0; }
    h1 { font-size: 16px; }
    h2 { font-size: 20px; letter-spacing: -.025em; }
    h3 { font-size: 17px; margin-bottom: 20px; }
    .intro { font-size: clamp(23px, 2vw, 30px); }
    .card-sub { margin: 5px 0 22px; color: var(--muted); }
    .grid-2, .stats-grid { display: grid; gap: 16px; }
    .grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .field { margin-bottom: 22px; }
    .field label { display: block; margin-bottom: 7px; font-weight: 500; }
    .input, .btn {
      min-height: 40px;
      padding: 8px 13px;
      border-radius: 8px;
      border: 1px solid #404040;
      background: #202020;
    }
    .input { width: 100%; min-width: 0; }
    .input::placeholder { color: #999; }
    .hint { display: block; margin-top: 6px; color: var(--muted); font-size: 13px; }
    .consent-row { display: flex; gap: 10px; align-items: flex-start; color: #ddd; }
    .consent-row input { margin: 3px 0; width: 16px; height: 16px; flex: none; accent-color: white; }
    .btn-row, .toolbar, .form-footer { display: flex; flex-wrap: wrap; gap: 10px; }
    .form-footer { margin-top: 18px; align-items: center; justify-content: flex-end; }
    .form-footer .alert { flex: 1 1 220px; margin: 0; }
    .btn {
      justify-content: center;
      text-decoration: none;
      font-weight: 500;
      font-size: 14px;
      gap: 8px;
      background: #ededed;
      color: #111;
      border-color: transparent;
    }
    .btn-secondary { color: var(--text); background: #1c1c1c; border-color: #404040; }
    .btn:hover { filter: brightness(.92); }
    .btn:disabled { opacity: .6; cursor: wait; }
    .btn-row .btn { flex: auto; }
    .camera-box, .pi-stream-wrap {
      display: grid;
      place-items: center;
      position: relative;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      margin: 0 auto 16px;
      min-height: 220px;
    }
    .camera-box { height: 272px; border-style: dashed; }
    .camera-box.has-photo {
      width: min(100%, 300px);
      height: auto;
      aspect-ratio: 3/4;
      min-height: 0;
    }
    .camera-box video, .preview-img, .face-box img {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
    }
    .mirrored { transform: scaleX(-1); }
    .face-guide { position: absolute; inset: 0; display: grid; place-items: center; }
    .face-oval {
      width: 62%;
      height: 62%;
      border: 2px dashed white;
      border-radius: 50%;
      box-shadow: 0 0 0 999px #0006;
    }
    .camera-placeholder, .empty-state {
      grid-column: 1/-1;
      text-align: center;
      padding: 26px 12px;
      color: var(--muted);
    }
    .camera-placeholder svg { display: block; margin: 0 auto 16px; width: 56px; height: 56px; stroke-width: 1; }
    .camera-placeholder strong { display: block; color: var(--text); margin-bottom: 4px; }
    .alert { padding: 12px; border: 1px solid; border-radius: 8px; margin-bottom: 16px; }
    .ok { color: var(--success); }
    .warn { color: #fcd788; }
    .err { color: #fca5a5; }

    /* Attendance and directory */
    .stats-grid { grid-template-columns: repeat(3, 1fr); margin-bottom: 18px; }
    .stat-label { color: var(--muted); }
    .stat-value { font-size: 28px; font-weight: 600; font-variant-numeric: tabular-nums; }
    #stat-updated { font-size: 20px; margin-top: 6px; }
    .toolbar { margin-bottom: 18px; }
    #search-filter { flex: 1 1 210px; }
    #date-filter { width: auto; }
    .table-wrap, .student-grid { border: 1px solid var(--border); border-radius: 10px; overflow: auto; }
    table { width: 100%; border-collapse: collapse; text-align: left; }
    th, td { padding: 12px 15px; white-space: nowrap; }
    th { font-weight: 500; color: var(--muted); }
    td, .student-card + .student-card { border-top: 1px solid var(--border); }
    td:first-child { white-space: normal; min-width: 130px; }
    tbody tr:hover, .student-card:hover { background: var(--surface-2); }
    .badge, .student-id { border: 1px solid #444; border-radius: 20px; padding: 2px 9px; font-size: 13px; }
    .time-badge { border: none; font-variant-numeric: tabular-nums; }
    .student-card { display: flex; gap: 14px; padding: 12px 16px; align-items: center; }
    .student-avatar { width: 42px; height: 42px; object-fit: cover; border-radius: 50%; }
    .student-meta { flex: 1; display: flex; align-items: center; gap: 12px; min-width: 0; }
    .student-name { flex: 1; font-weight: 600; }
    .student-date, .face-card-time { color: var(--muted); font-size: 13px; }
    .face-cards-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(min(116px, 100%), 1fr));
      gap: 10px;
      margin-bottom: 18px;
    }
    .face-cards-grid.compact {
      grid-template-columns: repeat(auto-fill, minmax(min(96px, 100%), 1fr));
      margin-bottom: 0;
    }
    .face-card { text-align: center; padding: 10px; background: var(--bg); border-radius: 10px; }
    .face-box {
      position: relative;
      display: grid;
      place-items: center;
      aspect-ratio: 1;
      background: var(--surface-2);
      border-radius: 7px;
      overflow: hidden;
      margin-bottom: 7px;
    }
    .face-card-name { font-weight: 500; }
    .modal-backdrop {
      z-index: 2;
      position: fixed;
      inset: 0;
      display: grid;
      place-items: center;
      padding: 12px;
      background: #000b;
    }
    .modal-card { width: min(100%, 740px); max-height: 94dvh; overflow: auto; }
    .modal-header { margin-bottom: 16px; align-items: flex-start; }
    .pi-stream-wrap img { width: 100%; max-height: 48dvh; object-fit: contain; }
    .toast {
      pointer-events: none;
      position: fixed;
      top: max(4px, env(safe-area-inset-top));
      left: 16px;
      max-width: calc(100% - 32px);
      background: var(--surface-2);
      border: 1px solid #444;
      border-radius: 10px;
      padding: 8px 12px;
      box-shadow: 0 8px 32px #0008;
      z-index: 3;
    }
    @media (max-width: 980px) {
      .app-shell { margin: 0; }
      .sidebar { position: static; width: auto; border: none; }
      .brand { border: 0; min-height: 52px; }
      .live-pill { position: absolute; top: 16px; right: 16px; margin: 0; }
      html { scroll-padding-bottom: calc(84px + env(safe-area-inset-bottom)); }
      .app-shell { padding-bottom: calc(84px + env(safe-area-inset-bottom)); }
      nav {
        position: fixed;
        inset: auto 0 0;
        z-index: 1;
        background: var(--surface);
        border-top: 1px solid var(--border);
        grid-template-columns: repeat(3, 1fr);
        padding: 6px 10px calc(6px + env(safe-area-inset-bottom));
      }
      .tab-btn { justify-content: center; padding: 10px 4px; }
    }
    @media (max-width: 700px) {
      .grid-2 { grid-template-columns: 1fr; }
      .tab-btn { flex-direction: column; gap: 4px; font-size: 13px; }
      .long { display: none; }
      .btn, .input { min-height: 44px; }
      .input { font-size: 16px; }
      .form-footer .btn, #date-filter { width: 100%; }
      .toolbar .btn { flex: auto; }
      .stats-grid { grid-template-columns: 1fr 1fr; gap: 10px; }
      .stat-card:last-child { grid-column: 1/-1; display: flex; align-items: center; justify-content: space-between; }
      #stat-updated { font-size: 16px; margin: 0; }
      .student-meta { flex-direction: column; align-items: flex-start; gap: 5px; }
      .modal-header h2 { font-size: 16px; }
      .face-cards-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 380px) {
      .live-pill { position: static; padding: 0 18px 8px; }
      .topbar { flex-wrap: wrap; }
      .btn-mark { padding-inline: 8px; }
    }
  </style>
</head>
<body>
  <div class="dots" aria-hidden="true"></div>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M8 3H5a2 2 0 0 0-2 2v3m13-5h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m8 0h3a2 2 0 0 0 2-2v-3M8 9v1m8-1v1m-8 5q4 4 8 0"/></svg> Smart Attendance</div>
      <nav aria-label="Primary navigation">
        <button class="tab-btn active" data-tab="enroll" aria-current="page"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M15 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M12.5 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M19 8v6m-3-3h6"/></svg><span>Enroll<span class="long"> Face</span></span></button>
        <button class="tab-btn" data-tab="attendance"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M5 4h14v17H5zM9 2v4h6V2zM9 13l2 2 4-4"/></svg><span>Attendance<span class="long"> Log</span></span></button>
        <button class="tab-btn" data-tab="students"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M15 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M12.5 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M16 3a4 4 0 0 1 0 8m2 4q4 1 4 6"/></svg><span><span class="long">Enrolled </span>Students</span></button>
      </nav>
      <div class="live-pill"><span class="live-dot"></span><span id="live-status">Live Sync Active</span></div>
    </aside>
    <header class="topbar">
      <h1 id="page-title">Enrollment</h1>
      <button type="button" id="open-pi-cam-btn" class="btn btn-mark" aria-haspopup="dialog">
        <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 6h4l2-3h6l2 3h4a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0"/></svg> Mark Attendance
      </button>
    </header>

    <section id="panel-enroll" class="panel active">
        <h2 class="intro">Student Face Enrollment</h2>
        <p class="card-sub">Enter the student’s details and add a clear, front-facing photo for automatic attendance.</p>
        <div id="camera-fallback-note" class="alert warn">
          Live browser camera requires HTTPS on mobile devices. You can still use the
          <strong>Take / Choose Photo</strong> button below to capture directly with your phone camera.
        </div>

        <form id="enroll-form">
          <div class="grid-2">
            <div class="card">
              <h3><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M15 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M12.5 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M19 8v6m-3-3h6"/></svg> Student details</h3>
              <div class="field">
                <label for="name">Full Name</label>
                <input class="input" id="name" name="name" maxlength="80" placeholder="e.g. Aarav Sharma" required>
                <span class="hint">Letters, numbers, spaces, hyphens and underscores.</span>
              </div>

              <div class="field">
                <label for="enrollment_number">Enrollment Number</label>
                <input class="input" id="enrollment_number" name="enrollment_number" maxlength="32" placeholder="e.g. 2024CS001" required>
                <span class="hint">Unique student ID (letters, numbers, hyphens, underscores).</span>
              </div>

              <label class="consent-row">
                <input type="checkbox" id="consent" name="consent" required>
                <span>I consent to storing my facial photo and enrollment details for automated attendance marking.</span>
              </label>

            </div>

            <div class="card">
              <h3><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 6h4l2-3h6l2 3h4a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0"/></svg> Face photo</h3>
              <div class="camera-box" id="camera-box">
                <video id="video" class="mirrored hidden" autoplay playsinline muted></video>
                <img id="preview-img" class="preview-img hidden" alt="Captured face preview">
                <div id="face-guide" class="face-guide hidden">
                  <div class="face-oval"></div>
                </div>
                <div id="camera-placeholder" class="camera-placeholder">
                  <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M8 3H5a2 2 0 0 0-2 2v3m13-5h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m8 0h3a2 2 0 0 0 2-2v-3M8 9v1m8-1v1m-8 5q4 4 8 0"/></svg>
                  <strong>Photo preview</strong>
                  Face the camera in good lighting.
                </div>
              </div>

              <canvas id="canvas" class="hidden"></canvas>
              <input id="file-input" type="file" accept="image/*" capture="user" class="hidden">

              <div class="btn-row">
                <button type="button" id="start-cam-btn" class="btn btn-secondary">Open Camera</button>
                <button type="button" id="capture-btn" class="btn btn-capture hidden">Capture Photo</button>
                <button type="button" id="retake-btn" class="btn btn-secondary hidden">Retake</button>
                <button type="button" id="switch-cam-btn" class="btn btn-secondary hidden">Flip Camera</button>
                <button type="button" id="upload-btn" class="btn btn-secondary">Take / Choose Photo</button>
              </div>
            </div>
          </div>
          <div class="form-footer">
            <div id="enroll-alert" class="alert" role="alert"></div>
            <button type="submit" id="submit-btn" class="btn btn-primary">Save &amp; Enroll Student</button>
          </div>
        </form>
    </section>

    <!-- ATTENDANCE LOG PANEL -->
    <section id="panel-attendance" class="panel">
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">Marked</div>
          <div class="stat-value" id="stat-marked">0</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Enrolled</div>
          <div class="stat-value" id="stat-enrolled">0</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Last Refresh</div>
          <div class="stat-value" id="stat-updated">--:--:--</div>
        </div>
      </div>

      <div class="card">
        <h2 class="card-title">Attendance Records</h2>
        <p class="card-sub">Automatically updates every 3 seconds as the Raspberry Pi camera recognizes students.</p>

        <div class="toolbar">
          <input type="date" id="date-filter" class="input" aria-label="Attendance date">
          <input type="search" aria-label="Search by name or enrollment number" id="search-filter" class="input" placeholder="Search name or enrollment no...">
          <button type="button" id="refresh-btn" class="btn btn-secondary"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M21 3v6h-6M3 21v-6h6M4 9a8 8 0 0 1 15-2l2 2M3 15l2 2a8 8 0 0 0 15-2"/></svg> Refresh</button>
          <a id="csv-link" class="btn btn-secondary" href="/api/attendance/csv" download><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/></svg> Export CSV</a>
        </div>

        <div id="attendance-face-cards" class="face-cards-grid hidden"></div>

        <div class="table-wrap" tabindex="0" role="region" aria-label="Attendance records">
          <table>
            <thead>
              <tr>
                <th>Student Name</th>
                <th>Enrollment No.</th>
                <th>Date</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody id="attendance-body">
              <tr><td colspan="4" class="empty-state">Loading attendance records...</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ENROLLED STUDENTS PANEL -->
    <section id="panel-students" class="panel">
      <div class="card">
        <h2 class="card-title">Enrolled Students</h2>
        <p class="card-sub">Students registered in the database and ready for recognition.</p>
        <div id="students-grid" class="student-grid">
          <div class="empty-state">Loading enrolled students...</div>
        </div>
      </div>
    </section>
  </div>

  <div id="attendance-toast" class="toast hidden" role="status" aria-live="polite">
    <span class="toast-dot"></span>
    <span id="attendance-toast-text"></span>
  </div>

  <!-- LIVE PI CAMERA MODAL -->
  <div id="pi-camera-modal" class="modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="pi-cam-title">
    <div class="modal-card">
      <div class="modal-header">
        <div>
          <h2 id="pi-cam-title">Raspberry Pi Camera — Mark Attendance</h2>
          <p class="card-sub" style="margin:4px 0 0">Look at the Pi camera module. Attendance marks automatically when your face is recognized.</p>
        </div>
        <button type="button" id="close-pi-cam-btn" class="btn btn-secondary">Close</button>
      </div>

      <div id="pi-cam-alert" class="alert" role="alert"></div>

      <div class="pi-stream-wrap">
        <img id="pi-cam-stream" class="hidden" alt="Live Raspberry Pi camera feed">
        <div id="pi-cam-placeholder" class="camera-placeholder">Connecting to Raspberry Pi camera...</div>
      </div>

      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
        <strong style="font-size:0.9rem">Marked Today</strong>
        <button type="button" id="retry-pi-cam-btn" class="btn btn-secondary" style="padding:6px 12px;font-size:0.8rem">Reconnect Camera</button>
      </div>
      <div id="pi-live-marked" class="live-feed-list">
        <div class="empty-state" style="padding:14px">No attendance marked today yet.</div>
      </div>
    </div>
  </div>

  <script>
    const dots = document.querySelector(".dots");
    const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
    const dimDots = () => dots.classList.remove("lit");
    document.addEventListener("pointermove", (event) => {
      if (reduceMotion.matches) return;
      dots.style.setProperty("--spot", event.clientX + "px " + event.clientY + "px");
      dots.classList.add("lit");
    });
    document.addEventListener("pointerleave", dimDots);
    document.addEventListener("pointercancel", dimDots);
    document.addEventListener("pointerup", (event) => {
      if (event.pointerType === "touch") dimDots();
    });
    window.addEventListener("blur", dimDots);
    reduceMotion.addEventListener?.("change", dimDots);

    const API_BASE = window.location.pathname.endsWith("/")
      ? window.location.pathname.slice(0, -1)
      : window.location.pathname;

    function apiUrl(path) {
      return (API_BASE || "") + path;
    }

    // Tab switching
    const tabButtons = document.querySelectorAll(".tab-btn");
    const panels = {
      enroll: document.getElementById("panel-enroll"),
      attendance: document.getElementById("panel-attendance"),
      students: document.getElementById("panel-students"),
    };

    function activateTab(tab) {
      document.getElementById("page-title").textContent = {
        enroll: "Enrollment", attendance: "Attendance", students: "Students"
      }[tab];
      tabButtons.forEach((b) => {
        const active = b.dataset.tab === tab;
        b.classList.toggle("active", active);
        if (active) b.setAttribute("aria-current", "page");
        else b.removeAttribute("aria-current");
      });
      Object.entries(panels).forEach(([k, el]) => el.classList.toggle("active", k === tab));
      if (tab === "attendance") loadAttendance();
      if (tab === "students") loadStudents();
    }

    tabButtons.forEach((btn) => {
      btn.addEventListener("click", () => activateTab(btn.dataset.tab));
    });

    // Camera & Photo handling
    const video = document.getElementById("video");
    const cameraBox = document.getElementById("camera-box");
    const canvas = document.getElementById("canvas");
    const previewImg = document.getElementById("preview-img");
    const faceGuide = document.getElementById("face-guide");
    const placeholder = document.getElementById("camera-placeholder");
    const startCamBtn = document.getElementById("start-cam-btn");
    const captureBtn = document.getElementById("capture-btn");
    const retakeBtn = document.getElementById("retake-btn");
    const switchCamBtn = document.getElementById("switch-cam-btn");
    const uploadBtn = document.getElementById("upload-btn");
    const fileInput = document.getElementById("file-input");
    const fallbackNote = document.getElementById("camera-fallback-note");

    let stream = null;
    let facingMode = "user";
    let capturedBlob = null;

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      fallbackNote.classList.add("show");
      startCamBtn.classList.add("hidden");
    }

    function stopStream() {
      if (stream) {
        stream.getTracks().forEach((t) => t.stop());
        stream = null;
      }
    }

    async function startCamera() {
      stopStream();
      capturedBlob = null;
      previewImg.classList.add("hidden");
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode, width: { ideal: 960 }, height: { ideal: 1280 } },
          audio: false,
        });
        video.srcObject = stream;
        cameraBox.classList.add("has-photo");
        video.classList.toggle("mirrored", facingMode === "user");
        video.classList.remove("hidden");
        faceGuide.classList.remove("hidden");
        placeholder.classList.add("hidden");
        startCamBtn.classList.add("hidden");
        captureBtn.classList.remove("hidden");
        switchCamBtn.classList.remove("hidden");
        retakeBtn.classList.add("hidden");
      } catch (err) {
        fallbackNote.classList.add("show");
        showAlert("Could not access live camera (" + err.message + "). Use Take / Choose Photo instead.", false);
      }
    }

    startCamBtn.addEventListener("click", startCamera);

    switchCamBtn.addEventListener("click", () => {
      facingMode = facingMode === "user" ? "environment" : "user";
      startCamera();
    });

    captureBtn.addEventListener("click", () => {
      if (!video.videoWidth) return;
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext("2d");
      if (facingMode === "user") {
        ctx.translate(canvas.width, 0);
        ctx.scale(-1, 1);
      }
      ctx.drawImage(video, 0, 0);
      canvas.toBlob((blob) => {
        if (!blob) return;
        capturedBlob = blob;
        previewImg.src = URL.createObjectURL(blob);
        previewImg.classList.remove("hidden");
        video.classList.add("hidden");
        faceGuide.classList.add("hidden");
        captureBtn.classList.add("hidden");
        switchCamBtn.classList.add("hidden");
        retakeBtn.classList.remove("hidden");
        stopStream();
      }, "image/jpeg", 0.92);
    });

    retakeBtn.addEventListener("click", startCamera);

    uploadBtn.addEventListener("click", () => fileInput.click());

    fileInput.addEventListener("change", () => {
      const file = fileInput.files && fileInput.files[0];
      if (!file) return;
      stopStream();
      capturedBlob = file;
      cameraBox.classList.add("has-photo");
      previewImg.src = URL.createObjectURL(file);
      previewImg.classList.remove("hidden");
      video.classList.add("hidden");
      faceGuide.classList.add("hidden");
      placeholder.classList.add("hidden");
      captureBtn.classList.add("hidden");
      switchCamBtn.classList.add("hidden");
      if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
        retakeBtn.classList.remove("hidden");
      }
    });

    // Enrollment Submit
    const enrollForm = document.getElementById("enroll-form");
    const enrollAlert = document.getElementById("enroll-alert");
    const submitBtn = document.getElementById("submit-btn");

    function showAlert(msg, ok) {
      enrollAlert.textContent = msg;
      enrollAlert.className = "alert show " + (ok ? "ok" : "err");
    }

    enrollForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!capturedBlob) {
        showAlert("Please capture or select a clear front-facing photo first.", false);
        return;
      }
      submitBtn.disabled = true;
      submitBtn.textContent = "Enrolling...";
      enrollAlert.className = "alert";

      const fd = new FormData();
      fd.append("name", document.getElementById("name").value.trim());
      fd.append("enrollment_number", document.getElementById("enrollment_number").value.trim());
      fd.append("consent", document.getElementById("consent").checked ? "on" : "");
      fd.append("photo", capturedBlob, "face.jpg");

      try {
        const res = await fetch(apiUrl("/api/enroll"), { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          showAlert(data.error || "Enrollment failed. Please try again.", false);
        } else {
          showAlert(data.message || "Enrolled successfully!", true);
          enrollForm.reset();
          cameraBox.classList.remove("has-photo");
          capturedBlob = null;
          previewImg.classList.add("hidden");
          placeholder.classList.remove("hidden");
          retakeBtn.classList.add("hidden");
          if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
            startCamBtn.classList.remove("hidden");
          }
          loadAttendance();
        }
      } catch (err) {
        showAlert("Network error while enrolling. Please check your connection.", false);
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Save & Enroll Student";
      }
    });

    // Attendance Log
    const dateFilter = document.getElementById("date-filter");
    const searchFilter = document.getElementById("search-filter");
    const attendanceBody = document.getElementById("attendance-body");
    const attendanceFaceCards = document.getElementById("attendance-face-cards");
    const csvLink = document.getElementById("csv-link");

    function todayISO() {
      const d = new Date();
      const pad = (n) => String(n).padStart(2, "0");
      return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    }

    dateFilter.value = todayISO();
    let cachedRecords = [];
    let seenTodayKeys = null;
    let toastTimer = null;

    function showAttendanceToast(name, timeStr) {
      const toast = document.getElementById("attendance-toast");
      const text = document.getElementById("attendance-toast-text");
      text.textContent = `Attendance marked — ${name} at ${timeStr}`;
      toast.classList.remove("hidden");
      if (toastTimer) clearTimeout(toastTimer);
      toastTimer = setTimeout(() => toast.classList.add("hidden"), 4500);
    }

    function checkNewAttendance(records, dateStr) {
      if (dateStr !== todayISO()) return;
      const keys = new Set(records.map((r) => `${r.name}__${r.enrollment_number || ""}`));
      if (seenTodayKeys === null) {
        seenTodayKeys = keys;
        return;
      }
      for (const r of records) {
        const k = `${r.name}__${r.enrollment_number || ""}`;
        if (!seenTodayKeys.has(k)) {
          showAttendanceToast(r.name, r.time);
          break;
        }
      }
      seenTodayKeys = keys;
    }

    function escapeHtml(str) {
      return String(str).replace(/[&<>"']/g, (c) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      }[c]));
    }

    function renderFaceCard(r) {
      const initials = escapeHtml((r.name || "?").trim().slice(0, 2).toUpperCase());
      const boxInner = r.face_url
        ? `<img src="${apiUrl(r.face_url)}" alt="${escapeHtml(r.name)}" loading="lazy">`
        : `<span>${initials}</span>`;
      return `
        <div class="face-card">
          <div class="face-box">${boxInner}</div>
          <div class="face-card-name">${escapeHtml(r.name)}</div>
          <div class="face-card-time">${escapeHtml(r.time)}</div>
        </div>
      `;
    }

    function renderAttendance() {
      const q = searchFilter.value.trim().toLowerCase();
      const filtered = cachedRecords.filter((r) =>
        !q || r.name.toLowerCase().includes(q) || (r.enrollment_number || "").toLowerCase().includes(q)
      );
      if (!filtered.length) {
        attendanceFaceCards.innerHTML = "";
        attendanceFaceCards.classList.add("hidden");
        attendanceBody.innerHTML = '<tr><td colspan="4" class="empty-state">No attendance marked for this date yet.</td></tr>';
        return;
      }
      attendanceFaceCards.innerHTML = filtered.map(renderFaceCard).join("");
      attendanceFaceCards.classList.remove("hidden");
      attendanceBody.innerHTML = filtered.map((r) => `
        <tr>
          <td><strong>${escapeHtml(r.name)}</strong></td>
          <td><span class="badge">${escapeHtml(r.enrollment_number || "Manual")}</span></td>
          <td>${escapeHtml(r.date)}</td>
          <td><span class="badge time-badge">${escapeHtml(r.time)}</span></td>
        </tr>
      `).join("");
    }

    async function loadAttendance() {
      const date = dateFilter.value || todayISO();
      csvLink.href = apiUrl(`/api/attendance/csv?date=${encodeURIComponent(date)}`);
      try {
        const res = await fetch(apiUrl(`/api/attendance?date=${encodeURIComponent(date)}`));
        if (!res.ok) return;
        const data = await res.json();
        cachedRecords = data.records || [];
        checkNewAttendance(cachedRecords, date);
        document.getElementById("stat-marked").textContent = cachedRecords.length;
        document.getElementById("stat-enrolled").textContent = data.enrolled_count ?? 0;
        document.getElementById("stat-updated").textContent = new Date().toLocaleTimeString();
        renderAttendance();
      } catch (_) {}
    }

    dateFilter.addEventListener("change", loadAttendance);
    searchFilter.addEventListener("input", renderAttendance);
    document.getElementById("refresh-btn").addEventListener("click", loadAttendance);

    // Enrolled Students
    async function loadStudents() {
      const grid = document.getElementById("students-grid");
      try {
        const res = await fetch(apiUrl("/api/students"));
        if (!res.ok) return;
        const data = await res.json();
        const students = data.students || [];
        if (!students.length) {
          grid.innerHTML = '<div class="empty-state">No students enrolled yet.</div>';
          return;
        }
        grid.innerHTML = students.map((s) => `
          <div class="student-card">
            <img class="student-avatar" src="${apiUrl(s.photo_url)}" alt="${escapeHtml(s.name)}" loading="lazy">
            <div class="student-meta">
              <div class="student-name">${escapeHtml(s.name)}</div>
              <div class="student-id">${escapeHtml(s.enrollment_number)}</div>
              <div class="student-date">Enrolled ${escapeHtml((s.enrolled_at || "").slice(0, 10))}</div>
            </div>
          </div>
        `).join("");
      } catch (_) {}
    }

    loadAttendance();
    setInterval(loadAttendance, 3000);

    // Live Raspberry Pi Camera ("Mark Attendance")
    const piModal = document.getElementById("pi-camera-modal");
    const piStreamImg = document.getElementById("pi-cam-stream");
    const piPlaceholder = document.getElementById("pi-cam-placeholder");
    const piAlert = document.getElementById("pi-cam-alert");
    const piLiveMarked = document.getElementById("pi-live-marked");
    let piPollTimer = null;

    function showPiAlert(msg, kind) {
      piAlert.textContent = msg;
      piAlert.className = "alert show " + kind;
    }

    async function refreshPiMarked() {
      try {
        const res = await fetch(apiUrl(`/api/attendance?date=${encodeURIComponent(todayISO())}`));
        if (!res.ok) return;
        const data = await res.json();
        const records = data.records || [];
        checkNewAttendance(records, todayISO());
        if (!records.length) {
          piLiveMarked.className = "live-feed-list";
          piLiveMarked.innerHTML = '<div class="empty-state" style="padding:14px">No attendance marked today yet.</div>';
          return;
        }
        piLiveMarked.className = "face-cards-grid compact";
        piLiveMarked.innerHTML = records.slice(0, 8).map(renderFaceCard).join("");
      } catch (_) {}
    }

    async function startPiCameraView() {
      piAlert.className = "alert";
      piStreamImg.classList.add("hidden");
      piPlaceholder.classList.remove("hidden");
      piPlaceholder.textContent = "Connecting to Raspberry Pi camera...";

      try {
        const res = await fetch(apiUrl("/api/camera/status"));
        const data = await res.json();
        if (!res.ok || !data.available) {
          piPlaceholder.textContent = "Raspberry Pi camera stream is offline.";
          showPiAlert(data.error || "Camera process (main.py) is not running.", "err");
          return;
        }
        piStreamImg.onload = () => {
          piPlaceholder.classList.add("hidden");
          piStreamImg.classList.remove("hidden");
          showPiAlert("Live Pi camera active — face recognition is running.", "ok");
        };
        piStreamImg.onerror = () => {
          piStreamImg.classList.add("hidden");
          piPlaceholder.classList.remove("hidden");
          piPlaceholder.textContent = "Camera stream disconnected.";
          showPiAlert("Lost connection to the Raspberry Pi camera stream.", "err");
        };
        piStreamImg.src = apiUrl("/api/camera/stream?t=" + Date.now());
      } catch (_) {
        piPlaceholder.textContent = "Could not reach server.";
        showPiAlert("Network error checking Raspberry Pi camera status.", "err");
      }
    }

    function openPiCamera() {
      piModal.classList.remove("hidden");
      document.querySelector(".app-shell").inert = true;
      document.getElementById("close-pi-cam-btn").focus();
      startPiCameraView();
      refreshPiMarked();
      if (piPollTimer) clearInterval(piPollTimer);
      piPollTimer = setInterval(() => {
        refreshPiMarked();
        loadAttendance();
      }, 2000);
    }

    function closePiCamera() {
      piModal.classList.add("hidden");
      document.querySelector(".app-shell").inert = false;
      document.getElementById("open-pi-cam-btn").focus();
      piStreamImg.onload = null;
      piStreamImg.onerror = null;
      piStreamImg.removeAttribute("src");
      piStreamImg.classList.add("hidden");
      if (piPollTimer) {
        clearInterval(piPollTimer);
        piPollTimer = null;
      }
    }

    document.getElementById("open-pi-cam-btn").addEventListener("click", openPiCamera);
    document.getElementById("close-pi-cam-btn").addEventListener("click", closePiCamera);
    document.getElementById("retry-pi-cam-btn").addEventListener("click", startPiCameraView);
    piModal.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closePiCamera();
      if (e.key === "Tab") {
        const first = document.getElementById("close-pi-cam-btn");
        const last = document.getElementById("retry-pi-cam-btn");
        if (e.target === (e.shiftKey ? first : last)) {
          e.preventDefault();
          (e.shiftKey ? last : first).focus();
        }
      }
    });
    piModal.addEventListener("click", (e) => {
      if (e.target === piModal) closePiCamera();
    });
  </script>
</body>
</html>
"""
