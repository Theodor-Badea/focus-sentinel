# FocusSentinel

> **Smart Task Tracker & AI-Powered Distraction Enforcer with "Wall of Shame"**

`FocusSentinel` is a collaborative terminal-based productivity suite designed for students and developers. It combines traditional task management and Pomodoro timers with real-time **Computer Vision**. If you get distracted by your phone or look away from your work during a focus session, FocusSentinel catches you, pauses your timer, logs an incident, and adds a snap to the local **Wall of Shame**.

---

## Features

* **Task & Time Tracking:** Create, organize, and track daily tasks using integrated Pomodoro sessions.
* **AI Distraction Sentinel:** Uses web-cam video streams (`OpenCV` + `YOLOv8`/`MediaPipe`) to automatically detect if you pick up your phone or lose focus.
* **The "Wall of Shame":** Automatically captures and logs funny web-cam snapshots when distractions are detected, accompanied by sarcastic alerts.
* **Modular Architecture:** Cleanly separated into Core/Database, AI Vision Engine, and Terminal UI (TUI).

---

## Tech Stack

* **Language:** Python 3.10+
* **Storage:** SQLite3
* **Computer Vision:** `OpenCV`, `Ultralytics YOLOv8` / `Google MediaPipe`
* **Terminal Interface:** `Rich` / `Textual`
* **Version Control:** Git & GitHub

---

## Project Structure

```text
focus-sentinel/
├── data/                   # Local database and shame gallery storage
├── assets/                 # Icons, images, and presentation assets
├── src/                    # Source code root
│   ├── main.py             # Application entry point
│   ├── core/               # Database, tasks, and Pomodoro timer logic
│   ├── vision/             # Webcam stream and AI detection engine
│   └── ui/                 # Terminal UI layout and Wall of Shame manager
├── tests/                  # Unit and integration tests
├── .gitignore              # Ignored files for Git tracking
├── README.md               # Project documentation
└── requirements.txt        # Python dependencies
