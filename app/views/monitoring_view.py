from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QPushButton, QHeaderView, QFrame, QInputDialog, QMessageBox, QLineEdit, QComboBox
)
from PySide6.QtGui import QPixmap, QColor
from PySide6.QtCore import Qt
from cv_engine.anpr_pipeline import ANPRPipeline
from app.workers.camera_worker import CameraWorker

CLASS_COLORS = {
    "RESIDENT": "#16a34a",
    "RESIDENT_FAMILY": "#15803d",
    "GUEST": "#2563eb",
    "COURIER": "#ea580c",
    "RIDE_HAILING": "#d97706",
    "CONTRACTOR": "#7c3aed",
    "UNKNOWN": "#64748b",
    "BLACKLISTED": "#dc2626",
}

class MonitoringView(QWidget):
    def __init__(self, api_client):
        super().__init__()
        self.api = api_client
        self.pipeline = ANPRPipeline(det_conf=0.35)
        self.workers: dict[str, CameraWorker] = {}
        self.video_labels: dict[str, QLabel] = {}
        self.status_labels: dict[str, QLabel] = {}
        self._events_cache: list[dict] = []
        self._pending_cache: list[dict] = []
        self._setup_ui()

    def _setup_ui(self):
        main = QVBoxLayout(self)

        # Prominent Blacklist Banner (hidden until triggered)
        self.alert_banner = QFrame()
        self.alert_banner.setVisible(False)
        self.alert_banner.setStyleSheet("background: #991b1b; border: 2px solid #f87171; border-radius: 8px; padding: 10px;")
        banner_row = QHBoxLayout(self.alert_banner)
        self.alert_text = QLabel("")
        self.alert_text.setStyleSheet("color: white; font-weight: bold; font-size: 14px;")
        dismiss_btn = QPushButton("Acknowledge Alert")
        dismiss_btn.clicked.connect(lambda: self.alert_banner.setVisible(False))
        banner_row.addWidget(self.alert_text)
        banner_row.addStretch()
        banner_row.addWidget(dismiss_btn)
        main.addWidget(self.alert_banner)

        # Camera feeds row
        self.cam_row = QHBoxLayout()
        main.addLayout(self.cam_row, stretch=2)

        # Controls + Recent Detections Table
        ctrl = QHBoxLayout()
        lbl = QLabel("Live Vehicle Detections (Guard Decision Support)")
        lbl.setStyleSheet("font-size: 15px; font-weight: bold;")
        refresh_btn = QPushButton("Refresh Cameras")
        refresh_btn.clicked.connect(self.start_cameras)
        correct_btn = QPushButton("Correct Plate / Manual Classify Selected")
        correct_btn.clicked.connect(self._manual_override_selected)
        ctrl.addWidget(lbl)
        ctrl.addStretch()
        ctrl.addWidget(refresh_btn)
        ctrl.addWidget(correct_btn)
        main.addLayout(ctrl)

        manual_bar = QFrame()
        manual_bar.setStyleSheet("QFrame { background: #1e293b; border: 1px solid #334155; border-radius: 6px; }")
        manual_row = QHBoxLayout(manual_bar)
        manual_row.setContentsMargins(10, 6, 10, 6)
        manual_lbl = QLabel("Manual Entry (camera down / unreadable):")
        manual_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; border: none; background: transparent;")
        self.manual_plate_input = QLineEdit()
        self.manual_plate_input.setPlaceholderText("Plate number, e.g. B 1234 XYZ")
        self.manual_plate_input.setFixedWidth(220)
        self.manual_plate_input.setStyleSheet("QLineEdit { background: #0f172a; border: 1px solid #475569; border-radius: 4px; padding: 6px; color: #f1f5f9; }")
        self.manual_plate_input.returnPressed.connect(self._submit_manual_detection)
        self.manual_camera_combo = QComboBox()
        self.manual_camera_combo.setMinimumWidth(240)
        self.manual_camera_combo.setStyleSheet("QComboBox { background: #0f172a; border: 1px solid #475569; border-radius: 4px; padding: 6px; color: #f1f5f9; }")
        manual_submit = QPushButton("Submit Manual")
        manual_submit.setStyleSheet("QPushButton { background: #2563eb; color: white; padding: 6px 12px; border-radius: 4px; font-weight: bold; } QPushButton:hover { background: #1d4ed8; }")
        manual_submit.clicked.connect(self._submit_manual_detection)
        manual_row.addWidget(manual_lbl)
        manual_row.addWidget(self.manual_plate_input)
        manual_row.addWidget(self.manual_camera_combo)
        manual_row.addWidget(manual_submit)
        manual_row.addStretch()
        main.addWidget(manual_bar)

        pending_lbl = QLabel("Pending Scans (confirm to record as visit/history)")
        pending_lbl.setStyleSheet("font-size: 14px; font-weight: bold; color: #f59e0b;")
        main.addWidget(pending_lbl)
        self.pending_table = QTableWidget(0, 7)
        self.pending_table.setHorizontalHeaderLabels([
            "Timestamp", "License Plate", "Direction", "Classification", "OCR Conf.", "Reason", "Actions"
        ])
        self.pending_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        main.addWidget(self.pending_table, stretch=2)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "Timestamp", "License Plate", "Direction", "Classification", "OCR Conf.", "Verification"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        main.addWidget(self.table, stretch=3)

    def refresh(self):
        self.start_cameras()

    def start_cameras(self):
        self.stop_cameras()
        self.manual_camera_combo.clear()
        try:
            cameras = self.api.get("/api/cameras")
        except Exception as exc:
            print(f"[UI DEBUG] cameras fetch failed: {exc}")
            cameras = []
        try:
            self._events_cache = self.api.get("/api/events", params={"limit": 30})
            self._render_table()
        except Exception as exc:
            print(f"[UI DEBUG] events fetch failed: {exc}")
        try:
            self._pending_cache = self.api.get("/api/pending-detections")
            self._render_pending()
        except Exception as exc:
            print(f"[UI DEBUG] pending fetch failed: {exc}")
            self._pending_cache = []
            self._render_pending()
        print(f"[UI DEBUG] cameras fetched: {len(cameras)}")

        for cam in cameras:
            self.manual_camera_combo.addItem(f"{cam['name']} [{cam['direction']}]", cam)
            if cam["status"] != "ACTIVE":
                continue
            cid = str(cam["id"])
            box = QFrame()
            box.setStyleSheet("background: #0f172a; border: 1px solid #334155; border-radius: 6px; padding: 6px;")
            vbox = QVBoxLayout(box)

            top = QHBoxLayout()
            name_lbl = QLabel(f"{cam['name']} [{cam['direction']}]")
            name_lbl.setStyleSheet("font-weight: bold;")
            st_lbl = QLabel("STARTING...")
            st_lbl.setStyleSheet("color: #38bdf8; font-size: 11px;")
            top.addWidget(name_lbl)
            top.addStretch()
            top.addWidget(st_lbl)

            vid_lbl = QLabel("Waiting for RTSP stream...")
            vid_lbl.setAlignment(Qt.AlignCenter)
            vid_lbl.setMinimumHeight(220)
            vid_lbl.setStyleSheet("background: #020617; color: #64748b;")

            vbox.addLayout(top)
            vbox.addWidget(vid_lbl)
            self.cam_row.addWidget(box)

            self.video_labels[cid] = vid_lbl
            self.status_labels[cid] = st_lbl

            worker = CameraWorker(cam, self.pipeline, self.api.base_url)
            worker.frame_ready.connect(self._on_frame)
            worker.status_changed.connect(self._on_cam_status)
            worker.start()
            self.workers[cid] = worker

    def stop_cameras(self):
        for w in self.workers.values():
            w.stop()
        self.workers.clear()
        while self.cam_row.count():
            item = self.cam_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _on_frame(self, cam_id: str, qimg):
        lbl = self.video_labels.get(cam_id)
        if not lbl:
            return
        target = lbl.size()
        if target.width() < 2 or target.height() < 2:
            target = qimg.size()
        pix = QPixmap.fromImage(qimg).scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        lbl.setPixmap(pix)

    def _on_cam_status(self, cam_id: str, status_txt: str):
        lbl = self.status_labels.get(cam_id)
        if lbl:
            lbl.setText(status_txt)

    def handle_ws_message(self, msg: dict):
        mtype = msg.get("type")
        if mtype == "PENDING_DETECTION":
            scan = msg.get("scan")
            if scan:
                self._pending_cache.insert(0, scan)
                self._pending_cache = self._pending_cache[:50]
                self._render_pending()
            return
        if mtype == "PENDING_REMOVED":
            scan_id = msg.get("scan_id")
            self._pending_cache = [s for s in self._pending_cache if str(s.get("id")) != str(scan_id)]
            self._render_pending()
            return

        ev = msg.get("event")
        if not ev:
            return
        if mtype == "NEW_DETECTION":
            self._events_cache.insert(0, ev)
            self._events_cache = self._events_cache[:50]
            if msg.get("is_blacklisted"):
                reason = msg.get("blacklist_reason") or "Blacklisted vehicle detected"
                self.alert_text.setText(f"BLACKLIST ALERT: {ev['plate_number']} ({ev['direction']}) — {reason}")
                self.alert_banner.setVisible(True)
        elif mtype == "EVENT_UPDATED":
            for idx, existing in enumerate(self._events_cache):
                if existing["id"] == ev["id"]:
                    self._events_cache[idx] = ev
                    break
        self._render_table()

    def _render_table(self):
        self.table.setRowCount(len(self._events_cache))
        for r, ev in enumerate(self._events_cache):
            cls_name = ev["classification"]
            bg = QColor(CLASS_COLORS.get(cls_name, "#64748b"))
            items = [
                QTableWidgetItem(ev["event_time"]),
                QTableWidgetItem(ev["plate_number"]),
                QTableWidgetItem(ev["direction"]),
                QTableWidgetItem(cls_name),
                QTableWidgetItem(f"{float(ev['ocr_confidence']):.2f}"),
                QTableWidgetItem(ev["verification_status"]),
            ]
            items[3].setBackground(bg)
            items[3].setForeground(QColor("#ffffff"))
            for c, it in enumerate(items):
                self.table.setItem(r, c, it)

    def _render_pending(self):
        self.pending_table.setRowCount(len(self._pending_cache))
        for r, scan in enumerate(self._pending_cache):
            cls_name = scan["classification"]
            bg = QColor(CLASS_COLORS.get(cls_name, "#64748b"))
            reason = scan.get("blacklist_reason") or ("Low OCR/confidence" if scan.get("verification_status") == "NEEDS_VERIFICATION" else "Awaiting confirmation")
            items = [
                QTableWidgetItem(scan["event_time"]),
                QTableWidgetItem(scan["plate_number"]),
                QTableWidgetItem(scan["direction"]),
                QTableWidgetItem(cls_name),
                QTableWidgetItem(f"{float(scan['ocr_confidence']):.2f}"),
                QTableWidgetItem(reason),
            ]
            items[3].setBackground(bg)
            items[3].setForeground(QColor("#ffffff"))
            for c, it in enumerate(items):
                self.pending_table.setItem(r, c, it)
            action_w = QWidget()
            a = QHBoxLayout(action_w)
            a.setContentsMargins(2, 2, 2, 2)
            confirm_btn = QPushButton("Confirm")
            confirm_btn.setStyleSheet("background:#16a34a;color:white;padding:4px;")
            dismiss_btn = QPushButton("Dismiss")
            dismiss_btn.setStyleSheet("background:#dc2626;color:white;padding:4px;")
            scan_id = str(scan["id"])
            confirm_btn.clicked.connect(lambda _=False, sid=scan_id: self._confirm_pending(sid))
            dismiss_btn.clicked.connect(lambda _=False, sid=scan_id: self._dismiss_pending(sid))
            a.addWidget(confirm_btn)
            a.addWidget(dismiss_btn)
            self.pending_table.setCellWidget(r, 6, action_w)

    def _confirm_pending(self, scan_id: str):
        try:
            self.api.post(f"/api/pending-detections/{scan_id}/confirm")
        except Exception as exc:
            QMessageBox.warning(self, "Confirm Error", str(exc))

    def _dismiss_pending(self, scan_id: str):
        try:
            self.api.post(f"/api/pending-detections/{scan_id}/dismiss")
        except Exception as exc:
            QMessageBox.warning(self, "Dismiss Error", str(exc))

    def _submit_manual_detection(self):
        plate = self.manual_plate_input.text().strip().upper()
        if not plate:
            QMessageBox.information(self, "Manual Entry", "Enter a plate number first.")
            return
        cam = self.manual_camera_combo.currentData()
        if not cam:
            QMessageBox.warning(self, "Manual Entry", "No camera available. Refresh cameras or check backend.")
            return
        try:
            self.api.post("/api/detections", {
                "plate_number": plate,
                "camera_id": str(cam["id"]),
                "direction": cam["direction"],
                "detection_confidence": 1.0,
                "ocr_confidence": 1.0,
                "image_path": None,
                "cropped_image_path": None,
                "auto_confirm": True,
            })
            self.manual_plate_input.clear()
        except Exception as exc:
            QMessageBox.warning(self, "Manual Entry Error", str(exc))

    def _manual_override_selected(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self._events_cache):
            QMessageBox.information(self, "Select Row", "Select a detection row first.")
            return
        ev = self._events_cache[row]
        plate, ok1 = QInputDialog.getText(self, "Verify / Correct Plate", "License Plate:", text=ev["plate_number"])
        if not ok1:
            return
        choices = ["RESIDENT", "RESIDENT_FAMILY", "GUEST", "COURIER", "RIDE_HAILING", "CONTRACTOR", "UNKNOWN", "BLACKLISTED"]
        cls_choice, ok2 = QInputDialog.getItem(self, "Manual Classification", "Classification:", choices, 0, False)
        if not ok2:
            return
        try:
            self.api.patch(f"/api/events/{ev['id']}", {"plate_number": plate, "classification": cls_choice})
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))
