import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from radio_client import RadioClient


RED = "#ff0033"
RED_BRIGHT = "#ff1e56"
RED_DARK = "#77001a"
GREEN = "#00ff66"
AMBER = "#ffc107"
BLACK = "#000000"
SURFACE = "#0a0307"
CARD = "#14050e"
BORDER = "#330b1e"
TEXT_MUTED = "#884460"


CHANNELS = [
    "CH-01 MILITAR",
    "CH-02 TÁTICO",
    "CH-03 OPERAÇÕES",
    "CH-04 COMANDO",
    "CH-05 VIP 🔒",
]


class RadioWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Rádio PTT Nextel")
        self.setMinimumSize(900, 560)
        self.resize(1280, 720)
        self.channel = CHANNELS[0]
        self.transmitting = False
        self.receiving = False
        self.audio_level = 0.0
        self.status_text = "CONECTANDO..."

        self.radio = RadioClient(
            self.update_status,
            self.update_receiving,
            self.update_level,
            self.show_error,
        )
        self.setup_ui()
        QTimer.singleShot(100, self.radio.start)

        self.level_timer = QTimer(self)
        self.level_timer.timeout.connect(self.refresh_status)
        self.level_timer.start(50)

    def setup_ui(self):
        self.setStyleSheet(
            f"""
            QWidget {{
                background: {BLACK};
                color: white;
                font-family: "Noto Sans", "DejaVu Sans";
            }}
            QLabel {{ background: transparent; }}
            QFrame {{
                background: {SURFACE};
                border: 1px solid {BORDER};
                border-radius: 18px;
            }}
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        brand = QLabel("●  RÁDIO PTT NEXTEL")
        brand.setStyleSheet(f"font-size: 20px; font-weight: 900; color: {RED_BRIGHT};")
        header.addWidget(brand)
        header.addStretch()

        self.status_label = QLabel("CONECTANDO")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet(
            f"""
            background: {CARD};
            border: 1px solid {AMBER};
            border-radius: 12px;
            color: white;
            font-size: 12px;
            font-weight: 900;
            padding: 8px 14px;
            """
        )
        header.addWidget(self.status_label)

        server_button = QPushButton("SERVIDOR")
        server_button.setCursor(Qt.PointingHandCursor)
        server_button.clicked.connect(self.open_server_dialog)
        server_button.setStyleSheet(
            f"""
            QPushButton {{
                background: {SURFACE}; border: 1px solid {BORDER};
                border-radius: 12px; color: {RED_BRIGHT}; font-weight: 900; padding: 8px 12px;
            }}
            QPushButton:hover {{ border-color: {RED}; }}
            """
        )
        header.addWidget(server_button)
        root.addLayout(header)

        ptt_card = QFrame()
        ptt_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        ptt_layout = QVBoxLayout(ptt_card)
        ptt_layout.setAlignment(Qt.AlignCenter)

        self.channel_label = QLabel(self.channel)
        self.channel_label.setAlignment(Qt.AlignCenter)
        self.channel_label.setStyleSheet("font-size: 16px; letter-spacing: 2px; font-weight: 900;")

        self.level = QLabel()
        self.level.setFixedSize(520, 18)
        self.level.setStyleSheet(
            f"background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 9px;"
        )

        self.ptt = QPushButton("PTT")
        self.ptt.setFixedSize(260, 260)
        self.ptt.setCursor(Qt.PointingHandCursor)
        self.style_ptt()
        self.ptt.pressed.connect(self.ptt_pressed)
        self.ptt.released.connect(self.ptt_released)

        ptt_layout.addWidget(self.channel_label)
        ptt_layout.addSpacing(8)
        ptt_layout.addWidget(self.level, 0, Qt.AlignCenter)
        ptt_layout.addSpacing(18)
        ptt_layout.addWidget(self.ptt, 0, Qt.AlignCenter)
        ptt_layout.addSpacing(12)

        ptt_hint = QLabel("SEGURE PTT • ESPAÇO • BOTÃO X")
        ptt_hint.setAlignment(Qt.AlignCenter)
        ptt_hint.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; font-weight: 800;")
        ptt_layout.addWidget(ptt_hint)
        root.addWidget(ptt_card)

        channel_card = QFrame()
        channel_card.setFixedHeight(112)
        channel_layout = QGridLayout(channel_card)
        channel_layout.setContentsMargins(10, 8, 10, 8)
        channel_layout.setSpacing(8)

        self.channel_buttons = []
        for index, channel in enumerate(CHANNELS):
            button = QPushButton(channel)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, c=channel: self.select_channel(c))
            button.setMinimumHeight(76)
            channel_layout.addWidget(button, 0, index)
            self.channel_buttons.append(button)
        self.refresh_channels()
        root.addWidget(channel_card)

    def style_ptt(self):
        if self.transmitting:
            border = RED_BRIGHT
            background = f"""
                qradialgradient(cx:0.5, cy:0.45, radius:0.68,
                stop:0 {RED_BRIGHT}, stop:0.58 {RED}, stop:1 {RED_DARK})
            """
            text = "TRANSMITINDO"
        else:
            border = RED
            background = f"""
                qradialgradient(cx:0.5, cy:0.42, radius:0.72,
                stop:0 #4a0715, stop:0.62 {CARD}, stop:1 {BLACK})
            """
            text = "PTT"
        self.ptt.setText(text)
        self.ptt.setStyleSheet(
            f"""
            QPushButton {{
                background: {background};
                border: 4px solid {border};
                border-radius: 130px;
                color: white;
                font-size: 24px;
                font-weight: 1000;
            }}
            """
        )

    def refresh_channels(self):
        for button in self.channel_buttons:
            active = button.text() == self.channel
            text_color = "white" if active else TEXT_MUTED
            button.setStyleSheet(
                f"""
                QPushButton {{
                    background: {CARD if active else SURFACE};
                    border: 1px solid {RED if active else BORDER};
                    border-radius: 12px;
                    color: {text_color};
                    font-size: 12px;
                    font-weight: 900;
                    padding: 8px;
                }}
                QPushButton:hover {{ border-color: {RED_BRIGHT}; color: white; }}
                """
            )

    def select_channel(self, channel):
        self.channel = channel
        self.channel_label.setText(channel)
        self.refresh_channels()
        self.radio.set_channel(channel)

    def ptt_pressed(self):
        self.transmitting = True
        self.style_ptt()
        self.radio.start_transmission()

    def ptt_released(self):
        self.transmitting = False
        self.style_ptt()
        self.radio.stop_transmission()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_X) and not event.isAutoRepeat():
            self.ptt_pressed()
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_X) and not event.isAutoRepeat():
            self.ptt_released()
        super().keyReleaseEvent(event)

    def update_status(self, status):
        self.status_text = status

    def update_receiving(self, receiving):
        self.receiving = receiving

    def update_level(self, level):
        self.audio_level = level

    def show_error(self, error):
        self.status_text = f"ERRO • {error}"

    def refresh_status(self):
        if self.transmitting:
            color = RED_BRIGHT
            text = "TRANSMITINDO"
        elif self.receiving:
            color = GREEN
            text = "RECEBENDO"
        else:
            color = AMBER
            text = self.status_text
        self.status_label.setText(text)
        self.status_label.setStyleSheet(
            f"""
            background: {CARD};
            border: 1px solid {color};
            border-radius: 12px;
            color: white;
            font-size: 12px;
            font-weight: 900;
            padding: 8px 14px;
            """
        )
        segments = 32
        active = int(self.audio_level * segments)
        meter = "".join("█" if index < active else "░" for index in range(segments))
        self.level.setText(meter)
        self.level.setAlignment(Qt.AlignCenter)
        self.level.setStyleSheet(
            f"""
            background: {SURFACE};
            border: 1px solid {BORDER};
            border-radius: 9px;
            color: {RED_BRIGHT};
            font-size: 10px;
            padding: 2px;
            """
        )

    def open_server_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Servidor global")
        dialog.setFixedSize(520, 180)
        dialog.setStyleSheet(
            f"""
            QDialog {{ background: {BLACK}; color: white; }}
            QLineEdit {{
                background: {CARD}; border: 1px solid {BORDER};
                border-radius: 10px; padding: 10px; color: white;
            }}
            QPushButton {{
                background: {RED_DARK}; border: 1px solid {RED};
                border-radius: 10px; padding: 10px; color: white; font-weight: 900;
            }}
            """
        )
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Host do servidor:"))
        host = QLineEdit()
        host.setText(self.radio.host)
        layout.addWidget(host)
        save = QPushButton("SALVAR E RECONECTAR")
        save.clicked.connect(lambda: (self.radio.set_host(host.text()), dialog.accept()))
        layout.addWidget(save)
        dialog.exec()

    def closeEvent(self, event):
        self.radio.close()
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = RadioWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
