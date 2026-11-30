from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QStackedWidget, QLabel
)
from app.api_client import APIClient
from app.views.login_view import LoginView
from app.views.dashboard_view import DashboardView
from app.views.monitoring_view import MonitoringView
from app.views.crud_views import (
    VehicleView, GuestView, BlacklistView, HistoryView
)
from app.workers.ws_worker import WebSocketWorker

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Residential Vehicle Monitoring System (ANPR)")
        self.resize(1360, 840)
        self.setStyleSheet("background-color: #0f172a; color: #f1f5f9;")

        self.api = APIClient()
        self.ws_worker = None

        self.root_stack = QStackedWidget()
        self.setCentralWidget(self.root_stack)

        self.login_view = LoginView(self.api)
        self.login_view.login_succeeded.connect(self._on_login)
        self.root_stack.addWidget(self.login_view)

        self.workspace = QWidget()
        ws_layout = QHBoxLayout(self.workspace)

        # Sidebar
        sidebar = QVBoxLayout()
        self.user_badge = QLabel("Operator")
        self.user_badge.setStyleSheet("font-weight: bold; padding: 8px; color: #38bdf8;")
        sidebar.addWidget(self.user_badge)

        self.pages = QStackedWidget()
        self.dashboard_view = DashboardView(self.api)
        self.monitoring_view = MonitoringView(self.api)
        self.vehicle_view = VehicleView(self.api)
        self.guest_view = GuestView(self.api)
        self.blacklist_view = BlacklistView(self.api)
        self.history_view = HistoryView(self.api)

        nav_items = [
            ("Live Monitoring", self.monitoring_view),
            ("Dashboard", self.dashboard_view),
            ("Vehicles", self.vehicle_view),
            ("Guests", self.guest_view),
            ("Blacklist", self.blacklist_view),
            ("Access & Visit History", self.history_view),
        ]
        for label, widget in nav_items:
            self.pages.addWidget(widget)
            btn = QPushButton(label)
            btn.setStyleSheet(
                "QPushButton { text-align: left; padding: 10px 14px; border-radius: 6px; background: #1e293b; }"
                "QPushButton:hover { background: #334155; }"
            )
            btn.clicked.connect(lambda checked=False, w=widget: self._switch_page(w))
            sidebar.addWidget(btn)

        sidebar.addStretch()
        logout_btn = QPushButton("Logout")
        logout_btn.setStyleSheet("background: #991b1b; padding: 10px; border-radius: 6px; font-weight: bold;")
        logout_btn.clicked.connect(self._on_logout)
        sidebar.addWidget(logout_btn)

        ws_layout.addLayout(sidebar, stretch=1)
        ws_layout.addWidget(self.pages, stretch=5)
        self.root_stack.addWidget(self.workspace)

    def _on_login(self, user_data: dict):
        self.user_badge.setText(f"{user_data['full_name']}\n({user_data['role']})")
        self.root_stack.setCurrentWidget(self.workspace)
        self.monitoring_view.start_cameras()
        self.ws_worker = WebSocketWorker()
        self.ws_worker.message_received.connect(self.monitoring_view.handle_ws_message)
        self.ws_worker.start()
        self._switch_page(self.monitoring_view)

    def _switch_page(self, widget):
        self.pages.setCurrentWidget(widget)
        if hasattr(widget, "refresh"):
            widget.refresh()

    def _on_logout(self):
        self.monitoring_view.stop_cameras()
        if self.ws_worker:
            self.ws_worker.stop()
            self.ws_worker = None
        self.api.logout()
        self.root_stack.setCurrentWidget(self.login_view)

    def closeEvent(self, event):
        self.monitoring_view.stop_cameras()
        if self.ws_worker:
            self.ws_worker.stop()
        super().closeEvent(event)
