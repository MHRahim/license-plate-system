# Residential Vehicle Monitoring System (ANPR)

Modular desktop + FastAPI + PostgreSQL + YOLOv8 + PaddleOCR system for residential gated-community vehicle identification and monitoring.

## Important Operational Scope
This system provides **real-time identification, classification, blacklist alerts, and audit logging** to assist security guards. It does **not** automatically actuate gates or make access decisions.

## Quick Start

### 1. Start PostgreSQL & FastAPI Backend
```bash
docker-compose up -d --build
```
The database initializes automatically from `database/schema_and_seed.sql`.
- Default Admin login: `admin` / `Admin@12345`
- Default Guard login: `guard_gate1` / `Admin@12345`
- API Docs: `http://localhost:8000/docs`

### 2. Configure YOLOv8 License Plate Model
Place your Indonesian license-plate-trained YOLOv8 weights at `models/yolov8_plate_id.pt` (or set `YOLO_MODEL_PATH` in `.env`).

### 3. Run the PySide6 Desktop Application
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

### 4. Package Desktop App with PyInstaller
```bash
pyinstaller --name "ResidentialANPR" --windowed --onedir main.py
```
