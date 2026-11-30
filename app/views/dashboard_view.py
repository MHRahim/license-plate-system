from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QTableWidget, QTableWidgetItem, QPushButton, QHeaderView
)

class DashboardView(QWidget):
    def __init__(self, api_client):
        super().__init__()
        self.api = api_client
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        header_row = QHBoxLayout()
        title = QLabel("Security Operations Dashboard")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        refresh_btn = QPushButton("Refresh Metrics")
        refresh_btn.clicked.connect(self.refresh)
        header_row.addWidget(title)
        header_row.addStretch()
        header_row.addWidget(refresh_btn)
        layout.addLayout(header_row)

        cards_row = QHBoxLayout()
        self.stat_labels = {}
        metrics = [
            ("total_registered_vehicles", "Registered Vehicles", "#3b82f6"),
            ("entries_today", "Entries Today", "#10b981"),
            ("exits_today", "Exits Today", "#6366f1"),
            ("vehicles_currently_inside", "Currently Inside", "#f59e0b"),
            ("active_guests", "Active Guests", "#06b6d4"),
        ]
        for key, label_text, color in metrics:
            card = QFrame()
            card.setStyleSheet(f"QFrame {{ background: #1e293b; border-left: 4px solid {color}; border-radius: 6px; padding: 12px; }}")
            vbox = QVBoxLayout(card)
            val_lbl = QLabel("0")
            val_lbl.setStyleSheet("font-size: 24px; font-weight: bold; color: #f8fafc;")
            name_lbl = QLabel(label_text)
            name_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
            vbox.addWidget(val_lbl)
            vbox.addWidget(name_lbl)
            cards_row.addWidget(card)
            self.stat_labels[key] = val_lbl
        layout.addLayout(cards_row)

        bl_title = QLabel("Recent Blacklist Detections")
        bl_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #f87171; margin-top: 12px;")
        layout.addWidget(bl_title)

        self.bl_table = QTableWidget(0, 4)
        self.bl_table.setHorizontalHeaderLabels(["Timestamp", "License Plate", "Direction", "Confidence"])
        self.bl_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.bl_table)

    def refresh(self):
        try:
            data = self.api.get("/api/dashboard")
            for k, lbl in self.stat_labels.items():
                lbl.setText(str(data.get(k, 0)))

            alerts = data.get("recent_blacklist_alerts", [])
            self.bl_table.setRowCount(len(alerts))
            for r, item in enumerate(alerts):
                self.bl_table.setItem(r, 0, QTableWidgetItem(item["event_time"]))
                self.bl_table.setItem(r, 1, QTableWidgetItem(item["plate_number"]))
                self.bl_table.setItem(r, 2, QTableWidgetItem(item["direction"]))
                self.bl_table.setItem(r, 3, QTableWidgetItem(f"{item['ocr_confidence']:.2f}"))
        except Exception:
            pass
