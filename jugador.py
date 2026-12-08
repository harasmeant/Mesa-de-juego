"""App del jugador: se conecta a la mesa del máster y ve en vivo la escena y la mesa de personajes.
Fase 1: solo mirar. El espejo de cada partida se guarda en Partidas/<partida>.mesa."""
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                               QPushButton, QScrollArea, QSizePolicy)

from marco import attach_frame
from mesa import PROJECTS, Board, Project, Stage, paint_backdrop, panel
from red import PUERTO, Cliente

MIRRORS = PROJECTS / 'Partidas'


class Jugador(QMainWindow):
    def __init__(self, theme):
        super().__init__()
        self.colors, self.traits, self.wallpaper, _ = theme
        self.backdrop, self.backdrop_cache = QPixmap(str(self.wallpaper)), None
        self.setWindowTitle('Mesa de juego · jugador')
        self.resize(1500, 950)
        box, lay = panel()
        top = QHBoxLayout()
        self.status = QLabel('Sin conectar', wordWrap=True)
        again = QPushButton('Conectar…')
        again.clicked.connect(self.conectar)
        top.addWidget(self.status, 1)
        top.addWidget(again)
        lay.addLayout(top)
        self.stage = Stage()
        self.stage.setMinimumSize(320, 180)
        self.stage.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.stage.show_image(self.wallpaper)
        lay.addWidget(self.stage, 2)
        self.board = Board(self.colors, self.traits)
        # Solo mirar: ni arrastrar tarjetas ni tocar la vida (la rueda sigue moviendo el scroll de debajo).
        self.board.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        scroll = QScrollArea(widgetResizable=True, frameShape=QScrollArea.Shape.NoFrame)
        scroll.setWidget(self.board)
        scroll.viewport().setAutoFillBackground(False)
        lay.addWidget(scroll, 3)
        self.setCentralWidget(box)
        attach_frame(self, lambda: self.colors, lambda: self.traits)
        self.setContentsMargins(24, 22, 24, 24)
        self.client = Cliente(MIRRORS, self.ver, self.status.setText)

    def closeEvent(self, event):
        self.client.sock.disconnected.disconnect()  # que al cerrar no escriba en una ventana que ya no está
        self.client.sock.abort()
        super().closeEvent(event)

    def paintEvent(self, event):
        paint_backdrop(self)

    def conectar(self):
        """Dirección del máster (su IP de Tailscale o la de casa), y el usuario y la contraseña que te dio."""
        settings = QSettings('mesa-de-juego', 'jugador')
        dialog = QDialog(self, windowTitle='Unirse a una partida')
        form = QFormLayout(dialog)
        host = QLineEdit(settings.value('host', ''), placeholderText='100.x.y.z o 192.168.…')
        nombre = QLineEdit(settings.value('usuario', ''))
        clave = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        form.addRow('Máster:', host)
        form.addRow('Usuario:', nombre)
        form.addRow('Contraseña:', clave)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted or not host.text().strip():
            return
        settings.setValue('host', host.text().strip())
        settings.setValue('usuario', nombre.text().strip())
        address, _, port = host.text().strip().partition(':')  # «ip:puerto» si el máster cambió el puerto
        self.client.conectar(address, nombre.text().strip(), clave.text(), int(port) if port.isdigit() else PUERTO)

    def ver(self, carpeta, vista):
        project = Project(carpeta)
        self.setWindowTitle(f'{carpeta.stem} · Mesa de juego · jugador')
        self.stage.show_image(carpeta / vista['escena'] if vista['escena'] else self.wallpaper)
        self.board.set_cards([(rel, project.char_state(rel)) for rel in project.characters],
                             lambda: None, lambda _: None)
        self.board.set_initiative(vista.get('iniciativa', False))
        self.board.set_current(vista.get('turno'))
