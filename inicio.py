"""Pantalla de inicio: «Administrar una mesa» (eres el máster, en este ordenador) o «Unirse a una mesa» (eres jugador,
con el código que te pasa el máster). Lo que se elige queda en choice: ('master', Project) o ('jugador', mesa o None)."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)

from jugador import guarda_mesa, mis_mesas
from mesa import PROJECTS, Project, comprueba, local_tables, paint_backdrop, panel


class Inicio(QDialog):
    def __init__(self, theme, master=True):
        super().__init__()
        self.colors, self.traits, wallpaper, _ = theme
        self.backdrop, self.backdrop_cache = QPixmap(str(wallpaper)), None
        self.choice, self.master = None, master
        self.setWindowTitle('Mesa de juego')
        self.resize(980, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(36, 28, 36, 28)
        lay.addWidget(QLabel('<span style="font-size: 30px; font-weight: bold">Mesa de juego</span>'))
        row = QHBoxLayout()
        row.setSpacing(24)
        lay.addLayout(row, 1)

        box, side = panel()
        box.setVisible(master)  # en Android solo se juega: la tablet no administra mesas
        side.addWidget(QLabel('<span style="font-size: 21px; font-weight: bold">Administrar una mesa</span>'))
        side.addWidget(QLabel('Eres el máster: tus partidas, en este ordenador.', objectName='muted'))
        self.local = QListWidget()
        self.local.itemDoubleClicked.connect(lambda _: self.open_local())
        side.addWidget(self.local, 1)
        buttons = QHBoxLayout()
        for text, slot in (('Abrir', self.open_local), ('Abrir otra…', self.open_other), ('Nueva…', self.new_table)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        side.addLayout(buttons)
        row.addWidget(box, 1)

        box, side = panel()
        side.addWidget(QLabel('<span style="font-size: 21px; font-weight: bold">Unirse a una mesa</span>'))
        side.addWidget(QLabel('Eres jugador: entra con el código que te pasa el máster.', objectName='muted'))
        self.joined = QListWidget()
        self.joined.itemDoubleClicked.connect(lambda _: self.join_saved())
        side.addWidget(self.joined, 1)
        buttons = QHBoxLayout()
        for text, slot in (('Entrar', self.join_saved), ('Con un código…', self.join_code), ('Olvidar', self.forget)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        side.addLayout(buttons)
        row.addWidget(box, 1)
        self.fill()

    def paintEvent(self, event):
        paint_backdrop(self)

    def fill(self):
        self.local.clear()
        for folder in local_tables() if self.master else ():
            item = QListWidgetItem(folder.stem + ('' if folder.parent == PROJECTS.resolve() else '   · en otra carpeta'))
            item.setData(Qt.ItemDataRole.UserRole, str(folder))
            item.setToolTip(str(folder))
            self.local.addItem(item)
        self.local.setCurrentRow(0)
        self.joined.clear()
        for entry in mis_mesas():
            item = QListWidgetItem(f"{entry.get('partida') or entry['codigo']} · como {entry['usuario']}"
                                   + ('' if entry.get('llave') else '  (pide contraseña)'))
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.joined.addItem(item)
        if not self.joined.count():
            self.joined.addItem(QListWidgetItem('Aún no te has unido a ninguna mesa: pulsa «Con un código…».'))
            self.joined.item(0).setFlags(Qt.ItemFlag.NoItemFlags)
        self.joined.setCurrentRow(0)

    # ---------- máster ----------

    def unlock(self, project):
        """Con contraseña de máster, hay que darla para administrarla."""
        while project.master_key:
            password, ok = QInputDialog.getText(self, 'Contraseña de máster', f'Contraseña de máster de «{project.folder.stem}»:',
                                                QLineEdit.EchoMode.Password)
            if not ok:
                return False
            if comprueba(password, project.master_key):
                return True
            QMessageBox.warning(self, 'Contraseña de máster', 'No es esa.')
        return True

    def administer(self, folder, create=False):
        try:
            project = Project.create(folder) if create else Project(folder)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, 'Administrar una mesa', f'No se pudo abrir {Path(folder).name}:\n{error}')
            return
        if self.unlock(project):
            self.choice = ('master', project)
            self.accept()

    def open_local(self):
        if self.local.currentItem():
            self.administer(self.local.currentItem().data(Qt.ItemDataRole.UserRole))

    def open_other(self):
        PROJECTS.mkdir(parents=True, exist_ok=True)
        folder = QFileDialog.getExistingDirectory(self, 'Abrir una mesa (carpeta .mesa)', str(PROJECTS))
        if folder:
            self.administer(folder)

    def new_table(self):
        name, ok = QInputDialog.getText(self, 'Nueva mesa', 'Nombre de la partida:')
        name = name.strip().replace('/', '-')
        if not (ok and name):
            return
        folder = PROJECTS / f'{name}.mesa'
        if folder.exists():
            QMessageBox.warning(self, 'Nueva mesa', f'Ya hay una mesa llamada «{name}».')
            return
        self.administer(folder, create=True)

    # ---------- jugador ----------

    def join_saved(self):
        if self.joined.currentItem() and self.joined.currentItem().data(Qt.ItemDataRole.UserRole):
            self.choice = ('jugador', self.joined.currentItem().data(Qt.ItemDataRole.UserRole))
            self.accept()

    def join_code(self):
        self.choice = ('jugador', None)
        self.accept()

    def forget(self):
        item = self.joined.currentItem()
        if item and item.data(Qt.ItemDataRole.UserRole) and QMessageBox.question(self, 'Olvidar mesa', f'¿Olvidar «{item.text()}» en este ordenador?') \
                == QMessageBox.StandardButton.Yes:
            guarda_mesa(item.data(Qt.ItemDataRole.UserRole), keep=False)
            self.fill()
