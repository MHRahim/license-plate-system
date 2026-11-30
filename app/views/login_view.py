from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QLineEdit, QPushButton, QFrame
)
from PySide6.QtCore import Qt, Signal

class LoginView(QWidget):
    login_succeeded = Signal(dict)

    def __init__(self, api_client):
        super().__init__()
        self.api = api_client
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignCenter)

        card = QFrame()
        card.setFixedWidth(400)
        card.setStyleSheet("QFrame { background: #1e293b; border-radius: 10px; padding: 24px; }")
        layout = QVBoxLayout(card)
        layout.setSpacing(14)

        title = QLabel("Residential ANPR Monitor")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #f8fafc;")
        title.setAlignment(Qt.AlignCenter)

        subtitle = QLabel("Security Gate Vehicle Identification System")
        subtitle.setStyleSheet("font-size: 12px; color: #94a3b8;")
        subtitle.setAlignment(Qt.AlignCenter)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Administrator Username")
        self.username_input.setStyleSheet("padding: 10px; border-radius: 6px; background: #0f172a; color: #f8fafc;")

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setStyleSheet("padding: 10px; border-radius: 6px; background: #0f172a; color: #f8fafc;")
        self.password_input.returnPressed.connect(self._handle_login)

        self.login_btn = QPushButton("Sign In")
        self.login_btn.setStyleSheet(
            "QPushButton { background: #2563eb; color: white; font-weight: bold; padding: 10px; border-radius: 6px; }"
            "QPushButton:hover { background: #1d4ed8; }"
        )
        self.login_btn.clicked.connect(self._handle_login)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #f87171; font-size: 12px;")

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.username_input)
        layout.addWidget(self.password_input)
        layout.addWidget(self.login_btn)
        layout.addWidget(self.error_label)
        root.addWidget(card)

    def _handle_login(self):
        username = self.username_input.text().strip()
        password = self.password_input.text()
        if not username or not password:
            self.error_label.setText("Please enter both username and password.")
            return
        try:
            self.error_label.setText("")
            user_data = self.api.login(username, password)
            self.password_input.clear()
            self.login_succeeded.emit(user_data)
        except Exception as exc:
            detail = getattr(getattr(exc, "response", None), "text", str(exc))
            self.error_label.setText(f"Authentication failed: {detail}")
