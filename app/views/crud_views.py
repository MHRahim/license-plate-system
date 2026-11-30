from datetime import datetime, timedelta, timezone
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QPushButton, QLineEdit, QHeaderView, QMessageBox, QInputDialog, QComboBox
)

class VehicleView(QWidget):
    def __init__(self, api_client):
        super().__init__()
        self.api = api_client
        self.rows = []
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search license plate...")
        search_btn = QPushButton("Search")
        search_btn.clicked.connect(self.refresh)
        add_btn = QPushButton("+ Register Vehicle")
        add_btn.clicked.connect(self.add_vehicle)
        deact_btn = QPushButton("Deactivate Selected")
        deact_btn.clicked.connect(self.deactivate_selected)
        top.addWidget(self.search_input)
        top.addWidget(search_btn)
        top.addWidget(add_btn)
        top.addWidget(deact_btn)
        layout.addLayout(top)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Plate", "Type", "Brand/Model", "Color", "Unit", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)

    def refresh(self):
        try:
            params = {"plate": self.search_input.text().strip()} if self.search_input.text().strip() else None
            self.rows = self.api.get("/api/vehicles", params=params)
            self.table.setRowCount(len(self.rows))
            for r, v in enumerate(self.rows):
                self.table.setItem(r, 0, QTableWidgetItem(v["plate_number"]))
                self.table.setItem(r, 1, QTableWidgetItem(v["vehicle_type"]))
                self.table.setItem(r, 2, QTableWidgetItem(f"{v.get('brand') or ''} {v.get('model') or ''}".strip()))
                self.table.setItem(r, 3, QTableWidgetItem(v.get("color") or ""))
                self.table.setItem(r, 4, QTableWidgetItem(v.get("residential_unit") or ""))
                self.table.setItem(r, 5, QTableWidgetItem(v["status"]))
        except Exception:
            pass

    def add_vehicle(self):
        plate, ok = QInputDialog.getText(self, "Register Vehicle", "License Plate (e.g., B 1234 XYZ):")
        if not ok or not plate.strip():
            return
        unit, _ = QInputDialog.getText(self, "Residential Unit", "House / Unit Number (e.g., Blok A-01):")
        brand, _ = QInputDialog.getText(self, "Brand", "Vehicle Brand:")
        model, _ = QInputDialog.getText(self, "Model", "Vehicle Model:")
        color, _ = QInputDialog.getText(self, "Color", "Vehicle Color:")
        try:
            self.api.post("/api/vehicles", {
                "plate_number": plate.strip(),
                "residential_unit": unit.strip(),
                "brand": brand.strip(),
                "model": model.strip(),
                "color": color.strip(),
            })
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))

    def deactivate_selected(self):
        r = self.table.currentRow()
        if r < 0 or r >= len(self.rows):
            return
        try:
            self.api.delete(f"/api/vehicles/{self.rows[r]['id']}")
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))


class GuestView(QWidget):
    def __init__(self, api_client):
        super().__init__()
        self.api = api_client
        self.rows = []
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        add_btn = QPushButton("+ Register Guest Pass (24h)")
        add_btn.clicked.connect(self.add_guest)
        revoke_btn = QPushButton("Revoke Selected")
        revoke_btn.clicked.connect(self.revoke_selected)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        top.addWidget(add_btn)
        top.addWidget(revoke_btn)
        top.addStretch()
        top.addWidget(refresh_btn)
        layout.addLayout(top)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Guest Name", "Plate", "Valid From", "Valid Until", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)

    def refresh(self):
        try:
            self.rows = self.api.get("/api/guests")
            self.table.setRowCount(len(self.rows))
            for r, g in enumerate(self.rows):
                self.table.setItem(r, 0, QTableWidgetItem(g["guest_name"]))
                self.table.setItem(r, 1, QTableWidgetItem(g["plate_number"]))
                self.table.setItem(r, 2, QTableWidgetItem(g["valid_from"]))
                self.table.setItem(r, 3, QTableWidgetItem(g["valid_until"]))
                self.table.setItem(r, 4, QTableWidgetItem(g["status"]))
        except Exception:
            pass

    def add_guest(self):
        try:
            residents = self.api.get("/api/residents")
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))
            return
        if not residents:
            QMessageBox.warning(self, "No Residents", "Create a resident record first.")
            return
        res_labels = [f"{r['house_number']} - {r['full_name']}" for r in residents]
        choice, ok = QInputDialog.getItem(self, "Select Host Resident", "Resident:", res_labels, 0, False)
        if not ok:
            return
        resident_id = residents[res_labels.index(choice)]["id"]
        gname, ok2 = QInputDialog.getText(self, "Guest Name", "Full Name:")
        if not ok2 or not gname.strip():
            return
        plate, ok3 = QInputDialog.getText(self, "Guest Plate", "License Plate:")
        if not ok3 or not plate.strip():
            return
        now = datetime.now(timezone.utc)
        try:
            self.api.post("/api/guests", {
                "guest_name": gname.strip(),
                "plate_number": plate.strip(),
                "resident_id": resident_id,
                "valid_from": now.isoformat(),
                "valid_until": (now + timedelta(hours=24)).isoformat(),
            })
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))

    def revoke_selected(self):
        r = self.table.currentRow()
        if r < 0 or r >= len(self.rows):
            return
        try:
            self.api.post(f"/api/guests/{self.rows[r]['id']}/revoke")
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))


class BlacklistView(QWidget):
    def __init__(self, api_client):
        super().__init__()
        self.api = api_client
        self.rows = []
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        add_btn = QPushButton("+ Add to Blacklist")
        add_btn.clicked.connect(self.add_entry)
        toggle_btn = QPushButton("Toggle Active/Inactive")
        toggle_btn.clicked.connect(self.toggle_selected)
        top.addWidget(add_btn)
        top.addWidget(toggle_btn)
        top.addStretch()
        layout.addLayout(top)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Plate Number", "Reason", "Date Added", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)

    def refresh(self):
        try:
            self.rows = self.api.get("/api/blacklist")
            self.table.setRowCount(len(self.rows))
            for r, b in enumerate(self.rows):
                self.table.setItem(r, 0, QTableWidgetItem(b["plate_number"]))
                self.table.setItem(r, 1, QTableWidgetItem(b["reason"]))
                self.table.setItem(r, 2, QTableWidgetItem(b["created_at"]))
                self.table.setItem(r, 3, QTableWidgetItem(b["status"]))
        except Exception:
            pass

    def add_entry(self):
        plate, ok = QInputDialog.getText(self, "Blacklist Vehicle", "License Plate:")
        if not ok or not plate.strip():
            return
        reason, ok2 = QInputDialog.getText(self, "Blacklist Reason", "Reason:")
        if not ok2 or not reason.strip():
            return
        try:
            self.api.post("/api/blacklist", {"plate_number": plate.strip(), "reason": reason.strip()})
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))

    def toggle_selected(self):
        r = self.table.currentRow()
        if r < 0 or r >= len(self.rows):
            return
        new_st = "INACTIVE" if self.rows[r]["status"] == "ACTIVE" else "ACTIVE"
        try:
            self.api.put(f"/api/blacklist/{self.rows[r]['id']}", {"status": new_st})
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))


class HistoryView(QWidget):
    def __init__(self, api_client):
        super().__init__()
        self.api = api_client
        layout = QVBoxLayout(self)

        filt = QHBoxLayout()
        self.plate_input = QLineEdit()
        self.plate_input.setPlaceholderText("Filter by Plate...")
        self.dir_combo = QComboBox()
        self.dir_combo.addItems(["ALL", "IN", "OUT"])
        search_btn = QPushButton("Filter Events & Visits")
        search_btn.clicked.connect(self.refresh)
        filt.addWidget(self.plate_input)
        filt.addWidget(self.dir_combo)
        filt.addWidget(search_btn)
        layout.addLayout(filt)

        layout.addWidget(QLabel("Paired Visits (Entry -> Exit)"))
        self.visit_table = QTableWidget(0, 5)
        self.visit_table.setHorizontalHeaderLabels(["Plate", "Classification", "Entry Time", "Exit Time", "Visit Status"])
        self.visit_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.visit_table)

        layout.addWidget(QLabel("Raw Access Events"))
        self.event_table = QTableWidget(0, 6)
        self.event_table.setHorizontalHeaderLabels(["Time", "Plate", "Direction", "Classification", "OCR Conf", "Verification"])
        self.event_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.event_table)

    def refresh(self):
        try:
            plate = self.plate_input.text().strip()
            params = {}
            if plate:
                params["plate"] = plate
            if self.dir_combo.currentText() != "ALL":
                params["direction"] = self.dir_combo.currentText()

            events = self.api.get("/api/events", params=params)
            self.event_table.setRowCount(len(events))
            for r, e in enumerate(events):
                self.event_table.setItem(r, 0, QTableWidgetItem(e["event_time"]))
                self.event_table.setItem(r, 1, QTableWidgetItem(e["plate_number"]))
                self.event_table.setItem(r, 2, QTableWidgetItem(e["direction"]))
                self.event_table.setItem(r, 3, QTableWidgetItem(e["classification"]))
                self.event_table.setItem(r, 4, QTableWidgetItem(f"{e['ocr_confidence']:.2f}"))
                self.event_table.setItem(r, 5, QTableWidgetItem(e["verification_status"]))

            visits = self.api.get("/api/visits", params={"plate": plate} if plate else None)
            self.visit_table.setRowCount(len(visits))
            for r, v in enumerate(visits):
                self.visit_table.setItem(r, 0, QTableWidgetItem(v["plate_number"]))
                self.visit_table.setItem(r, 1, QTableWidgetItem(v["classification"]))
                self.visit_table.setItem(r, 2, QTableWidgetItem(v.get("entry_time") or "-"))
                self.visit_table.setItem(r, 3, QTableWidgetItem(v.get("exit_time") or "Still Inside"))
                self.visit_table.setItem(r, 4, QTableWidgetItem(v["status"]))
        except Exception:
            pass
