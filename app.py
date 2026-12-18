import math
import sys
import webbrowser

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QInputDialog,
    QGraphicsDropShadowEffect,
)

from radio_client import RadioClient


RED = "#ff0033"
RED_BRIGHT = "#ff1e56"
RED_DARK = "#77001a"
GREEN = "#00ff66"
AMBER = "#ffc107"
GOLD = "#ffd700"
BLACK = "#000000"
SURFACE = "#0a0307"
CARD = "#14050e"
BORDER = "#330b1e"
TEXT_MUTED = "#884460"
PAYPAL_URL = "https://www.paypal.com/donate/?hosted_button_id=REPB3R2VW4AVA"
APK_RELEASES_URL = "https://github.com/lokaovida-eng/RadioPTTZFlip/releases"
CHANNELS = [
    "CH-01 MILITAR",
    "CH-02 TÁTICO",
    "CH-03 OPERAÇÕES",
    "CH-04 COMANDO",
    "CH-05 VIP 🔒",
]


class AudioVisualizer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.level = 0.0
        self.active = False
        self.phase = 0.0
        self.setMinimumSize(120, 26)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_audio_state(self, level, active):
        self.level = max(0.0, min(1.0, level))
        self.active = active
        self.phase += 0.36
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        count = 11
        bar_width = 4
        gap = 5
        total_width = count * bar_width + (count - 1) * gap
        left = (self.width() - total_width) / 2
        center_y = self.height() / 2
        for index in range(count):
            wave = (math.sin(self.phase + index * 0.8) + 1) / 2
            height = 4
            if self.active:
                height = 5 + int((self.level * 14) + wave * 6)
            color = QColor(RED_BRIGHT if index % 2 == 0 else RED_DARK)
            if not self.active:
                color.setAlpha(150)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            x = left + index * (bar_width + gap)
            painter.drawRoundedRect(
                int(x),
                int(center_y - height / 2),
                bar_width,
                height,
                2,
                2,
            )


class RadioWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Rádio PTT Nextel")
        self.setMinimumSize(760, 500)
        self.resize(930, 590)
        self.channel = CHANNELS[0]
        self.unlocked_vip = False
        self.transmitting = False
        self.receiving = False
        self.audio_level = 0.0
        self.status_text = "Conectando ao servidor global..."
        self.mode = "INTERNET_GLOBAL"
        self.pulse_phase = 0.0
        self.radio = RadioClient(
            self.update_status,
            self.update_receiving,
            self.update_level,
            self.show_error,
        )
        self.setup_ui()
        QTimer.singleShot(100, self.radio.start)

        self.animation_timer = QTimer(self)
        self.animation_timer.timeout.connect(self.animate_ui)
        self.animation_timer.start(70)

    def setup_ui(self):
        self.setStyleSheet(
            f"""
            QWidget {{
                background: {BLACK};
                color: white;
                font-family: "Noto Sans", "DejaVu Sans";
            }}
            QLabel {{ background: transparent; border: none; border-radius: 0; }}
            QFrame#modeCard, QFrame#radioCard, QFrame#channelCard {{
                background: {SURFACE};
                border: 1px solid {BORDER};
                border-radius: 14px;
            }}
            """
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(7)

        header = QHBoxLayout()
        header.setSpacing(8)
        logo = QLabel("◉")
        logo.setFixedWidth(30)
        logo.setStyleSheet(
            f"color: {RED_BRIGHT}; font-size: 24px; font-weight: 900; background: transparent;"
        )
        header.addWidget(logo)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        brand = QLabel("RÁDIO PTT NEXTEL")
        brand.setStyleSheet(
            f"font-size: 17px; font-weight: 900; letter-spacing: 1px; color: {RED_BRIGHT};"
        )
        subtitle = QLabel("Comunicador Tático Redside")
        subtitle.setStyleSheet(f"font-size: 10px; color: #e2b6c8;")
        title_box.addWidget(brand)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()

        self.status_label = QLabel("SINTONIZADO")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setMinimumWidth(140)
        header.addWidget(self.status_label)

        self.server_button = QPushButton("⚙ SERVIDOR")
        self.server_button.setCursor(Qt.PointingHandCursor)
        self.server_button.clicked.connect(self.open_server_dialog)
        header.addWidget(self.server_button)
        root.addLayout(header)

        self.mode_card = QFrame()
        self.mode_card.setObjectName("modeCard")
        mode_layout = QHBoxLayout(self.mode_card)
        mode_layout.setContentsMargins(4, 4, 4, 4)
        mode_layout.setSpacing(4)
        self.local_mode_button = QPushButton("◉  WI-FI LOCAL")
        self.global_mode_button = QPushButton("◎  INTERNET GLOBAL")
        for button, mode in (
            (self.local_mode_button, "WIFI_LOCAL"),
            (self.global_mode_button, "INTERNET_GLOBAL"),
        ):
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumHeight(36)
            button.clicked.connect(lambda checked=False, selected=mode: self.select_mode(selected))
            mode_layout.addWidget(button)
        root.addWidget(self.mode_card)

        self.radio_card = QFrame()
        self.radio_card.setObjectName("radioCard")
        self.radio_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        radio_layout = QVBoxLayout(self.radio_card)
        radio_layout.setContentsMargins(14, 8, 14, 7)
        radio_layout.setSpacing(3)

        radio_top = QHBoxLayout()
        self.network_label = QLabel("REDE SUBNET LOCAL")
        self.network_label.setStyleSheet(
            f"font-size: 10px; letter-spacing: 1px; font-weight: 900; color: {RED_BRIGHT};"
        )
        radio_top.addWidget(self.network_label)
        radio_top.addStretch()
        self.channel_next = QPushButton()
        self.channel_next.setCursor(Qt.PointingHandCursor)
        self.channel_next.clicked.connect(self.next_channel)
        self.channel_next.setText(f"{self.channel}   ↻")
        radio_top.addWidget(self.channel_next)
        radio_layout.addLayout(radio_top)

        self.visualizer = AudioVisualizer()
        radio_layout.addWidget(self.visualizer)

        center = QHBoxLayout()
        center.addStretch()
        self.ptt = QPushButton()
        self.ptt.setFixedSize(124, 124)
        self.ptt.setCursor(Qt.PointingHandCursor)
        self.ptt.pressed.connect(self.ptt_pressed)
        self.ptt.released.connect(self.ptt_released)
        self.ptt_shadow = QGraphicsDropShadowEffect(self.ptt)
        self.ptt_shadow.setOffset(0, 0)
        self.ptt_shadow.setBlurRadius(16)
        self.ptt_shadow.setColor(QColor(RED))
        self.ptt.setGraphicsEffect(self.ptt_shadow)
        center.addWidget(self.ptt)
        center.addStretch()
        radio_layout.addLayout(center)

        self.radio_status_label = QLabel("Segure o PTT ou pressione Espaço para falar")
        self.radio_status_label.setAlignment(Qt.AlignCenter)
        self.radio_status_label.setStyleSheet(
            f"font-size: 10px; font-weight: 800; color: {RED_BRIGHT};"
        )
        radio_layout.addWidget(self.radio_status_label)
        root.addWidget(self.radio_card, 1)

        channel_card = QFrame()
        channel_card.setObjectName("channelCard")
        channel_layout = QGridLayout(channel_card)
        channel_layout.setContentsMargins(7, 5, 7, 6)
        channel_layout.setHorizontalSpacing(5)
        channel_layout.setVerticalSpacing(3)
        label = QLabel("CANAIS TÁTICOS • 5 DISPONÍVEIS")
        label.setStyleSheet(
            f"font-size: 9px; font-weight: 900; letter-spacing: 1px; color: {RED_BRIGHT};"
        )
        channel_layout.addWidget(label, 0, 0, 1, len(CHANNELS))
        self.channel_buttons = []
        for index, channel in enumerate(CHANNELS):
            button = QPushButton("CH-05 🔒" if index == 4 else channel.split()[0])
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumHeight(34)
            button.clicked.connect(lambda checked=False, value=channel: self.select_channel(value))
            channel_layout.addWidget(button, 1, index)
            self.channel_buttons.append(button)
        root.addWidget(channel_card)

        footer = QHBoxLayout()
        footer.setSpacing(7)
        self.paypal_button = QPushButton("♡  APOIAR PROJETO NO PAYPAL  ➜")
        self.paypal_button.setCursor(Qt.PointingHandCursor)
        self.paypal_button.clicked.connect(lambda: self.open_url(PAYPAL_URL))
        footer.addWidget(self.paypal_button, 1)

        download_label = QLabel("📻 APK Rádio PTT v2.4.2 Pro")
        download_label.setStyleSheet(
            f"font-size: 9px; font-weight: 800; color: white; padding-left: 4px;"
        )
        footer.addWidget(download_label)
        self.download_button = QPushButton("BAIXAR  ↗")
        self.download_button.setCursor(Qt.PointingHandCursor)
        self.download_button.clicked.connect(lambda: self.open_url(APK_RELEASES_URL))
        footer.addWidget(self.download_button)
        root.addLayout(footer)

        self.refresh_mode()
        self.refresh_channels()
        self.refresh_ptt()
        self.refresh_status()

    def button_style(self, active=False, accent=RED):
        bg = CARD if active else SURFACE
        text = "white" if active else TEXT_MUTED
        return f"""
            QPushButton {{
                background: {bg};
                border: 1px solid {accent if active else BORDER};
                border-radius: 10px;
                color: {text};
                font-size: 10px;
                font-weight: 900;
                padding: 6px 9px;
            }}
            QPushButton:hover {{ border-color: {RED_BRIGHT}; color: white; }}
            QPushButton:pressed {{ background: {RED_DARK}; }}
        """

    def refresh_mode(self):
        self.local_mode_button.setStyleSheet(
            self.button_style(self.mode == "WIFI_LOCAL", RED_BRIGHT)
        )
        self.global_mode_button.setStyleSheet(
            self.button_style(self.mode == "INTERNET_GLOBAL", RED_BRIGHT)
        )
        self.network_label.setText(
            "REDE SUBNET LOCAL" if self.mode == "WIFI_LOCAL" else "CANAL GLOBAL PTT"
        )

    def refresh_channels(self):
        for index, (button, channel) in enumerate(zip(self.channel_buttons, CHANNELS)):
            active = channel == self.channel
            accent = AMBER if index == 4 and not active else RED_BRIGHT
            button.setStyleSheet(self.button_style(active, accent))
            if index == 4 and not self.unlocked_vip:
                button.setText("CH-05 🔒")
            elif index == 4:
                button.setText("CH-05 VIP")

    def refresh_ptt(self):
        if self.transmitting:
            color, caption, status = RED_BRIGHT, "PTT ON", "🎙  TRANSMITINDO VOZ PTT..."
        elif self.receiving:
            color, caption, status = GREEN, "PTT", "🔊  RECEBENDO ÁUDIO..."
        else:
            color, caption = RED, "PTT"
            status = self.status_text
        self.ptt.setText(f"◉\n{caption}")
        self.ptt.setStyleSheet(
            f"""
            QPushButton {{
                background: qradialgradient(cx:0.46, cy:0.38, radius:0.76,
                    stop:0 {CARD}, stop:0.66 #12040b, stop:1 {BLACK});
                border: 3px solid {color};
                border-radius: 62px;
                color: white;
                font-size: 14px;
                font-weight: 900;
                letter-spacing: 1px;
            }}
            QPushButton:pressed {{
                background: qradialgradient(cx:0.46, cy:0.38, radius:0.76,
                    stop:0 {RED_BRIGHT}, stop:0.68 {RED}, stop:1 {RED_DARK});
            }}
            """
        )
        self.radio_status_label.setText(status)

    def refresh_status(self):
        if self.transmitting:
            color, text = RED_BRIGHT, "TRANSMITINDO"
        elif self.receiving:
            color, text = GREEN, "RECEBENDO"
        elif "ERRO" in self.status_text or "INDISPONÍVEL" in self.status_text:
            color, text = RED_BRIGHT, self.status_text
        elif self.mode == "WIFI_LOCAL":
            color, text = AMBER, "SINTONIZADO"
        else:
            color, text = AMBER, self.status_text
        self.status_label.setText(text)
        self.status_label.setStyleSheet(
            f"""
            background: {CARD};
            border: 1px solid {color};
            border-radius: 12px;
            color: white;
            font-size: 9px;
            font-weight: 900;
            padding: 6px 10px;
            """
        )

    def animate_ui(self):
        if self.transmitting and not self.radio.transmitting:
            self.transmitting = False
        self.pulse_phase += 0.12
        main_color = GREEN if self.receiving else RED_BRIGHT if self.transmitting else RED
        pulse = 14 + (1 + math.sin(self.pulse_phase)) * (10 if self.transmitting else 5)
        self.ptt_shadow.setColor(QColor(main_color))
        self.ptt_shadow.setBlurRadius(pulse)
        self.visualizer.set_audio_state(
            self.audio_level,
            self.transmitting or self.receiving,
        )
        self.refresh_ptt()
        self.refresh_status()

    def select_mode(self, mode):
        if mode == self.mode:
            return
        self.mode = mode
        self.radio.set_mode(mode)
        self.refresh_mode()

    def select_channel(self, channel):
        if channel == CHANNELS[4] and not self.unlocked_vip:
            password, accepted = QInputDialog.getText(
                self,
                "Canal VIP CH-05",
                "Digite a senha tática para acessar o canal VIP:",
                QLineEdit.Password,
            )
            if not accepted:
                return
            if password.strip() != "xxt":
                QMessageBox.warning(self, "Acesso negado", "Senha incorreta.")
                return
            self.unlocked_vip = True
        self.channel = channel
        self.radio.set_channel(channel)
        self.channel_next.setText(f"{channel}   ↻")
        self.refresh_channels()

    def next_channel(self):
        current_index = CHANNELS.index(self.channel)
        self.select_channel(CHANNELS[(current_index + 1) % len(CHANNELS)])

    def ptt_pressed(self):
        if self.transmitting:
            return
        self.transmitting = True
        self.radio.start_transmission()
        self.transmitting = self.radio.transmitting
        self.refresh_ptt()
        self.refresh_status()

    def ptt_released(self):
        if not self.transmitting:
            return
        self.transmitting = False
        self.radio.stop_transmission()
        self.refresh_ptt()
        self.refresh_status()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_X) and not event.isAutoRepeat():
            self.ptt_pressed()
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_X) and not event.isAutoRepeat():
            self.ptt_released()
            event.accept()
            return
        super().keyReleaseEvent(event)

    def update_status(self, status):
        self.status_text = status

    def update_receiving(self, receiving):
        self.receiving = receiving

    def update_level(self, level):
        self.audio_level = level

    def show_error(self, error):
        self.status_text = f"ERRO • {error}"

    def open_server_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Servidor Global")
        dialog.setFixedSize(440, 150)
        dialog.setStyleSheet(
            f"""
            QDialog {{ background: {BLACK}; color: white; }}
            QLabel {{ color: white; }}
            QLineEdit {{
                background: {CARD}; border: 1px solid {BORDER};
                border-radius: 9px; padding: 8px; color: white;
            }}
            """
        )
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("IP ou host do servidor global"))
        host = QLineEdit()
        host.setText(self.radio.host)
        layout.addWidget(host)
        save = QPushButton("SALVAR E RECONECTAR")
        save.setStyleSheet(self.button_style(True))
        save.clicked.connect(lambda: (self.radio.set_host(host.text()), dialog.accept()))
        layout.addWidget(save)
        dialog.exec()

    @staticmethod
    def open_url(url):
        webbrowser.open(url)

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
