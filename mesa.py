#!/usr/bin/env python3
"""Mesa de juego: proyectos de sesión con escenas (fondos para el proyector, como diapositivas),
parámetros de música para la IA y fichas de personaje.

Un proyecto es una carpeta Nombre.mesa/ con proyecto.json, imagenes/ y personajes/.
Los archivos importados se copian dentro, así el proyecto se puede mover entero."""
import json
import os
import shutil
import subprocess
import sys
from itertools import count
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDockWidget, QFileDialog, QGridLayout,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSlider, QTextBrowser,
                               QVBoxLayout, QWidget)

HERE = Path(__file__).resolve().parent
PROJECTS = HERE / 'proyectos'
DEFAULT_WALLPAPER = HERE / 'recursos' / 'fondo.png'
IMAGES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif')
IMAGE_FILTER = 'Imágenes (' + ' '.join('*' + s for s in IMAGES) + ')'
TEXTS = ('.md', '.txt', '.json')
PROJECTOR_TITLE = 'Mesa de juego · proyector'

# PrOSperus instalado o, si no, el del repositorio. Sin él: paleta fija y sin filigrana.
for _path in ('/usr/lib/prosperus', str(Path.home() / 'Proyectos/PrOSperus-desktop/desktop')):
    if _path not in sys.path:
        sys.path.append(_path)
try:
    from prosperus.theme_state import current_palette, current_traits, state_dir
    from prosperus.window_frame import attach_frame
except ImportError:
    attach_frame = None

FALLBACK = SimpleNamespace(base='#171411', panel='#231e1b', card='#2c2724', hover='#3c3530', border='#524942',
                           accent='#c5b8af', text='#e6e4e2', muted='#a79f99', shade='#0f0d0b')

# Música. Las etiquetas van en castellano; el prompt, en inglés, que es lo que mejor entienden los modelos.
STYLES = {'Folk medieval': 'medieval folk', 'Celta': 'celtic folk', 'Taberna': 'lively tavern music',
          'Orquestal épico': 'epic orchestral', 'Ambiente oscuro': 'dark ambient'}
INSTRUMENTS = [('percussion', 'Percusión', 'percussion'),
               ('winds', 'Vientos (flauta, gaita)', 'flute and woodwinds'),
               ('strings', 'Cuerdas (laúd, violín)', 'lute and fiddle'),
               ('brass', 'Metales', 'brass'),
               ('choir', 'Coros', 'choir'),
               ('ambience', 'Ambiente (lluvia, fuego)', 'ambient nature sounds')]
MOODS = [('intensity', 'Intensidad', 'calma', 'intensa', 'calm', 'intense'),
         ('softness', 'Suavidad', 'áspera', 'suave', 'harsh', 'soft and gentle'),
         ('tempo', 'Tempo', 'lento', 'rápido', 'slow tempo', 'fast tempo'),
         ('darkness', 'Tono', 'luminoso', 'oscuro', 'bright and hopeful', 'dark and ominous'),
         ('tension', 'Tensión', 'relajada', 'tensa', 'relaxed', 'tense and suspenseful')]
DEFAULT_PARAMS = {k: 30 for k, *_ in INSTRUMENTS} | {k: 50 for k, *_ in MOODS}


def amount(value, word):
    """Cuánto pesa un instrumento (0-100) dicho en palabras; 0 lo omite (las negaciones confunden al modelo)."""
    if value == 0:
        return ''
    return ('a touch of ' if value <= 30 else '' if value <= 65 else 'prominent ' if value < 90 else 'dominant ') + word


def lean(value, low, high):
    """Deslizador de dos polos: en el centro no dice nada."""
    if 35 <= value <= 65:
        return ''
    word = low if value < 35 else high
    return 'very ' + word if value < 15 or value > 85 else word


def build_prompt(scene):
    p = scene['params']
    parts = [STYLES.get(scene['style'], scene['style'])]
    parts += [amount(p[k], word) for k, _, word in INSTRUMENTS]
    parts += [lean(p[k], low, high) for k, *_, low, high in MOODS]
    text = ', '.join(x for x in parts if x) + ', instrumental, seamless loop for a tabletop RPG scene'
    intent = scene['intent'].strip()
    return text + ('. ' + intent if intent else '')


def new_scene(image):
    return {'image': str(image), 'style': 'Folk medieval', 'intent': '', 'params': dict(DEFAULT_PARAMS)}


def normalize(scene):
    """Escena leída de disco con los campos que falten (proyectos de versiones anteriores)."""
    return {**new_scene(''), **scene, 'params': {**DEFAULT_PARAMS, **scene.get('params', {})}}


class Project:
    def __init__(self, folder):
        self.folder = Path(folder)
        data = json.loads((self.folder / 'proyecto.json').read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError('proyecto.json no es un proyecto')
        self.scenes = [normalize(s) for s in data.get('escenas', [])]
        self.characters = list(data.get('personajes', []))

    @classmethod
    def create(cls, folder):
        folder = Path(folder)
        for sub in ('imagenes', 'personajes'):
            (folder / sub).mkdir(parents=True, exist_ok=True)
        (folder / 'proyecto.json').write_text('{"version": 1}', encoding='utf-8')
        return cls(folder)

    def save(self):
        data = {'version': 1, 'escenas': self.scenes, 'personajes': self.characters}
        tmp = self.folder / 'proyecto.json.tmp'
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(self.folder / 'proyecto.json')  # atómico: un corte no deja el proyecto a medias

    def import_file(self, source, sub):
        """Copia el archivo dentro del proyecto sin pisar otro del mismo nombre; devuelve su ruta relativa."""
        source = Path(source)
        target, n = self.folder / sub / source.name, 2
        while target.exists():
            target, n = self.folder / sub / f'{source.stem}_{n}{source.suffix}', n + 1
        shutil.copy2(source, target)
        return f'{sub}/{target.name}'

    def path(self, rel):
        return self.folder / rel


def load_theme():
    """Con PrOSperus en marcha: su paleta, su filigrana y el fondo del proyecto que tiene abierto.
    Si no: paleta fija, sin filigrana, y el fondo de DND."""
    try:
        directory = state_dir()
        data = json.loads((directory / 'theme.json').read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError
    except (NameError, OSError, TypeError, ValueError):
        return FALLBACK, None, DEFAULT_WALLPAPER, False
    wallpaper = Path(data.get('wallpaper') or '')
    return (current_palette(directory), current_traits(directory),
            wallpaper if wallpaper.is_file() else DEFAULT_WALLPAPER, True)


def rgba(color, alpha):
    c = QColor(color)
    return f'rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})'


def stylesheet(c):
    return f"""
    QWidget {{ color: {c.text}; font-size: 14px; }}
    QMainWindow::separator {{ background: transparent; width: 8px; height: 8px; }}
    QDockWidget {{ color: {c.accent}; }}
    QDockWidget::title {{ background: {rgba(c.panel, 235)}; padding: 6px 10px;
        border-top-left-radius: 8px; border-top-right-radius: 8px; }}
    QWidget#dock {{ background: {rgba(c.panel, 205)}; border-bottom-left-radius: 8px; border-bottom-right-radius: 8px; }}
    QPushButton, QComboBox, QLineEdit, QPlainTextEdit, QTextBrowser, QListWidget {{
        background: {c.card}; border: 1px solid {c.border}; border-radius: 6px; padding: 5px 8px; }}
    QPushButton:hover, QComboBox:hover {{ background: {c.hover}; }}
    QListWidget::item {{ padding: 4px; border-radius: 6px; }}
    QListWidget::item:selected {{ background: {c.hover}; color: {c.text}; border: 1px solid {c.accent}; }}
    QSlider::groove:horizontal {{ height: 4px; background: {c.border}; border-radius: 2px; }}
    QSlider::sub-page:horizontal {{ background: {c.accent}; border-radius: 2px; }}
    QSlider::handle:horizontal {{ background: {c.accent}; width: 14px; margin: -6px 0; border-radius: 7px; }}
    QLabel#muted {{ color: {c.muted}; font-size: 12px; }}
    QMenuBar, QMenu {{ background: {c.panel}; }}
    QMenuBar::item:selected, QMenu::item:selected {{ background: {c.hover}; }}
    """


def apply_palette(app, c):
    """Fondo de diálogos y paneles sueltos (las hojas de estilo solo pintan dentro)."""
    pal = app.palette()
    for role, color in ((QPalette.ColorRole.Window, c.base), (QPalette.ColorRole.Base, c.card),
                        (QPalette.ColorRole.Button, c.card), (QPalette.ColorRole.Highlight, c.hover),
                        (QPalette.ColorRole.WindowText, c.text), (QPalette.ColorRole.Text, c.text),
                        (QPalette.ColorRole.ButtonText, c.text)):
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(c))


class StagePainting:
    """Imagen ajustada sobre negro. Vista previa y proyector pintan igual: lo que ves es lo que sale."""

    def __init__(self):
        super().__init__()
        self.pixmap = QPixmap()

    def show_image(self, path):
        self.pixmap = QPixmap(str(path))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if not self.pixmap.isNull():
            size = self.pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect((self.width() - size.width()) // 2, (self.height() - size.height()) // 2,
                           size.width(), size.height())
            painter.drawPixmap(target, self.pixmap)


class Stage(StagePainting, QWidget):
    pass


class Projector(StagePainting, QOpenGLWidget):
    """Ventana del proyector, pintada con OpenGL: la imagen se escala en la gráfica, no en la CPU.
    Es la misma gráfica con la que compone Sway, que la lleva a la salida (el HDMI cuelga de la NVIDIA)."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(PROJECTOR_TITLE)
        self.setCursor(Qt.CursorShape.BlankCursor)  # sin puntero encima del mapa


class Mesa(QMainWindow):
    def __init__(self, theme):
        super().__init__()
        self.colors, self.traits, wallpaper, prosperus = theme
        self.backdrop, self.backdrop_cache = QPixmap(str(wallpaper)), None
        self.default_scene = new_scene(wallpaper)  # la que se ve sin proyecto o sin escenas
        self.project, self.scenes, self.keys, self.loading = None, {}, count(), False
        self.setWindowTitle('Mesa de juego')
        self.resize(1500, 900)
        self.preview = Stage()
        self.preview.setMinimumSize(320, 180)  # crece con la ventana; Sway la coloca en mosaico a cualquier tamaño
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.projector = Projector()
        self.build_center()
        self.scenes_dock = self.build_scenes()
        self.music_dock = self.build_music()
        self.chars_dock = self.build_characters()
        self.build_menus()
        if prosperus and attach_frame:
            attach_frame(self, lambda: self.colors, lambda: self.traits)
            self.setContentsMargins(24, 22, 24, 24)  # menú y paneles por dentro de la filigrana de las esquinas
        self.show_scene()

    # ---------- construcción ----------

    def dock(self, title, area):
        content = QWidget()
        content.setObjectName('dock')
        content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        dock = QDockWidget(title, self)
        dock.setObjectName(title)
        # Con desplazamiento: Sway puede dar a la ventana un hueco pequeño y nada debe quedar cortado.
        scroll = QScrollArea(widgetResizable=True, frameShape=QScrollArea.Shape.NoFrame)
        scroll.setWidget(content)
        scroll.viewport().setAutoFillBackground(False)
        dock.setWidget(scroll)
        self.addDockWidget(area, dock)
        return dock, content

    def build_center(self):
        center = QWidget()
        lay = QVBoxLayout(center)
        lay.addWidget(self.preview, 1)
        self.counter = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.counter)
        row = QHBoxLayout()
        self.screens = QComboBox(minimumContentsLength=6)
        self.screens.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.fill_screens()
        app = QGuiApplication.instance()
        app.screenAdded.connect(self.fill_screens)
        app.screenRemoved.connect(self.fill_screens)
        self.project_button = QPushButton()
        row.addStretch()
        row.addWidget(QLabel('Pantalla:'))
        row.addWidget(self.screens)
        row.addWidget(self.project_button)
        row.addStretch()
        lay.addLayout(row)
        self.setCentralWidget(center)

    def build_scenes(self):
        dock, w = self.dock('Escenas', Qt.DockWidgetArea.LeftDockWidgetArea)
        lay = QVBoxLayout(w)
        self.slides = QListWidget()
        self.slides.setIconSize(QSize(160, 90))
        self.slides.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.slides.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.slides.currentRowChanged.connect(lambda _: self.show_scene())
        self.slides.model().rowsMoved.connect(lambda *_: self.save())
        lay.addWidget(self.slides)
        for buttons in ((('Importar…', self.import_images), ('Quitar', self.remove_scene)),
                        (('◀ Anterior', self.prev_scene), ('Siguiente ▶', self.next_scene))):
            row = QHBoxLayout()
            for text, slot in buttons:
                button = QPushButton(text)
                button.clicked.connect(slot)
                row.addWidget(button)
            lay.addLayout(row)
        return dock

    def build_music(self):
        dock, w = self.dock('Música', Qt.DockWidgetArea.RightDockWidgetArea)
        grid = QGridLayout(w)
        self.style = QComboBox()
        self.style.addItems(STYLES)
        self.style.currentTextChanged.connect(self.edit)
        grid.addWidget(QLabel('Estilo'), 0, 0)
        grid.addWidget(self.style, 0, 1, 1, 3)
        self.sliders = {}
        row = 1
        for key, name, _ in INSTRUMENTS:
            value = QLabel()
            slider = self.slider(key, value.setNum)
            grid.addWidget(QLabel(name), row, 0)
            grid.addWidget(slider, row, 1, 1, 2)
            grid.addWidget(value, row, 3)
            row += 1
        for key, name, low, high, *_ in MOODS:
            grid.addWidget(QLabel(name), row, 0)
            for col, text in ((1, low), (3, high)):
                label = QLabel(text, objectName='muted')
                grid.addWidget(label, row, col)
            grid.addWidget(self.slider(key), row, 2)
            row += 1
        self.intent = QLineEdit(placeholderText='Intención: p. ej. «persecución por los tejados»')
        self.intent.textChanged.connect(self.edit)
        grid.addWidget(self.intent, row, 0, 1, 4)
        self.prompt = QPlainTextEdit(readOnly=True)
        grid.addWidget(QLabel('Prompt para la IA'), row + 1, 0, 1, 4)
        grid.addWidget(self.prompt, row + 2, 0, 1, 4)
        copy = QPushButton('Copiar prompt')
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.prompt.toPlainText()))
        grid.addWidget(copy, row + 3, 0, 1, 4)
        return dock

    def slider(self, key, also=None):
        slider = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, minimumWidth=100)
        slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # las flechas pasan escena, no mueven deslizadores
        if also:
            slider.valueChanged.connect(also)
        slider.valueChanged.connect(self.edit)
        self.sliders[key] = slider
        return slider

    def build_characters(self):
        dock, w = self.dock('Personajes', Qt.DockWidgetArea.RightDockWidgetArea)
        lay = QVBoxLayout(w)
        self.chars = QListWidget()
        self.chars.currentItemChanged.connect(self.show_character)
        self.chars.itemDoubleClicked.connect(
            lambda item: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.char_path(item)))))
        self.sheet = QTextBrowser()
        button = QPushButton('Importar ficha…')
        button.clicked.connect(self.import_characters)
        lay.addWidget(self.chars)
        lay.addWidget(self.sheet, 2)
        lay.addWidget(button)
        self.tabifyDockWidget(self.music_dock, dock)
        self.music_dock.raise_()
        return dock

    def build_menus(self):
        def action(menu, text, slot, *keys, checkable=False):
            a = QAction(text, self, checkable=checkable)
            a.setShortcuts(list(keys))
            a.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)  # también con el proyector delante
            (a.toggled if checkable else a.triggered).connect(slot)
            menu.addAction(a)
            return a

        bar = self.menuBar()
        files = bar.addMenu('&Archivo')
        action(files, 'Nuevo proyecto…', self.new_project, 'Ctrl+N')
        action(files, 'Abrir proyecto…', self.open_project, 'Ctrl+O')
        files.addSeparator()
        action(files, 'Importar imágenes…', self.import_images, 'Ctrl+I')
        action(files, 'Importar ficha de personaje…', self.import_characters)
        files.addSeparator()
        action(files, 'Salir', self.close, 'Ctrl+Q')
        edit = bar.addMenu('&Editar')
        action(edit, 'Escena anterior', self.prev_scene, 'PgUp', 'Left')
        action(edit, 'Escena siguiente', self.next_scene, 'PgDown', 'Right')
        action(edit, 'Quitar escena', self.remove_scene)
        view = bar.addMenu('&Ver')
        self.project_action = action(view, 'Proyector', self.set_projecting, 'F5', checkable=True)
        self.project_button.clicked.connect(self.project_action.toggle)
        self.set_projecting(False)
        view.addSeparator()
        for dock in (self.scenes_dock, self.music_dock, self.chars_dock):
            view.addAction(dock.toggleViewAction())

    # ---------- fondo con el estilo de PrOSperus ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.backdrop.isNull():
            painter.fillRect(self.rect(), QColor(self.colors.base))
            return
        if self.backdrop_cache is None or self.backdrop_cache.size() != self.size():
            scaled = self.backdrop.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                          Qt.TransformationMode.SmoothTransformation)
            image = scaled.copy(QRect((scaled.width() - self.width()) // 2, (scaled.height() - self.height()) // 2,
                                      self.width(), self.height()))
            veil = QPainter(image)
            shade = QColor(self.colors.shade)
            shade.setAlpha(150)
            veil.fillRect(image.rect(), shade)
            veil.end()
            self.backdrop_cache = image
        painter.drawPixmap(0, 0, self.backdrop_cache)

    # ---------- proyector ----------

    def fill_screens(self, *_):
        self.screens.clear()
        for screen in QGuiApplication.screens():
            g = screen.geometry()
            self.screens.addItem(f'{screen.name()} · {g.width()}×{g.height()}')
        self.screens.setCurrentIndex(self.screens.count() - 1)  # el último conectado suele ser el proyector

    def set_projecting(self, on):
        self.project_button.setText('Quitar proyección (F5)' if on else 'Proyectar (F5)')
        if not on:
            self.projector.hide()
            return
        screen = QGuiApplication.screens()[max(self.screens.currentIndex(), 0)]
        self.projector.setScreen(screen)
        if not os.environ.get('SWAYSOCK'):
            self.projector.showFullScreen()
            return
        # Con Wayland la ventana no elige pantalla: se lo pide a Sway (como el salvapantallas de PrOSperus).
        # A pantalla completa tapa todo lo demás de esa salida: en el proyector solo sale la mesa.
        self.projector.show()
        self.place_projector(screen.name())

    def place_projector(self, output, tries=30):
        """Sway tarda un poco en mostrar la ventana nueva: se reintenta hasta que la encuentra (3 s como mucho)."""
        if not self.project_action.isChecked():  # se quitó antes de llegar aquí
            return
        # Mover y ampliar en una sola orden: la pantalla completa se aplica en la salida de destino.
        if sway(f'[pid={os.getpid()} title="proyector$"] move container to output "{output}", fullscreen enable'):
            # El foco vuelve al panel: el máster sigue manejando la mesa desde su pantalla.
            QTimer.singleShot(150, lambda: sway(f'[pid={os.getpid()} title="Mesa de juego$"] focus'))
        elif tries:
            QTimer.singleShot(100, lambda: self.place_projector(output, tries - 1))
        else:
            self.statusBar().showMessage(f'No se pudo llevar el proyector a {output}.')

    # ---------- escenas ----------

    def scene(self):
        item = self.slides.currentItem()
        return self.scenes[item.data(Qt.ItemDataRole.UserRole)] if item else self.default_scene

    def image_path(self, scene):
        return self.project.path(scene['image']) if self.project and scene is not self.default_scene \
            else Path(scene['image'])

    def show_scene(self):
        scene = self.scene()
        self.loading = True
        self.style.setCurrentText(scene['style'])
        self.intent.setText(scene['intent'])
        for key, slider in self.sliders.items():
            slider.setValue(scene['params'][key])
        self.loading = False
        self.prompt.setPlainText(build_prompt(scene))
        path = self.image_path(scene)
        self.preview.show_image(path)
        self.projector.show_image(path)
        n = self.slides.count()
        self.counter.setText(f'Escena {self.slides.currentRow() + 1} de {n}' if n else 'Sin escenas: fondo por defecto')

    def edit(self, *_):
        if self.loading:
            return
        scene = self.scene()
        scene['style'] = self.style.currentText()
        scene['intent'] = self.intent.text()
        scene['params'] = {k: s.value() for k, s in self.sliders.items()}
        self.prompt.setPlainText(build_prompt(scene))
        self.save()

    def add_slide(self, scene):
        key = next(self.keys)
        self.scenes[key] = scene
        thumb = QPixmap(str(self.project.path(scene['image']))).scaled(
            160, 90, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        item = QListWidgetItem(QIcon(thumb), Path(scene['image']).stem)
        item.setData(Qt.ItemDataRole.UserRole, key)
        self.slides.addItem(item)

    def prev_scene(self):
        self.slides.setCurrentRow(max(self.slides.currentRow() - 1, 0))

    def next_scene(self):
        self.slides.setCurrentRow(min(self.slides.currentRow() + 1, self.slides.count() - 1))

    def remove_scene(self):
        """Quita la escena de la lista; la imagen se queda en imagenes/ por si se quiere recuperar."""
        item = self.slides.takeItem(self.slides.currentRow())
        if item:
            del self.scenes[item.data(Qt.ItemDataRole.UserRole)]
            self.save()
            self.show_scene()

    # ---------- personajes ----------

    def char_path(self, item):
        return self.project.path(item.data(Qt.ItemDataRole.UserRole))

    def add_character(self, rel):
        item = QListWidgetItem(Path(rel).name)
        item.setData(Qt.ItemDataRole.UserRole, rel)
        self.chars.addItem(item)

    def show_character(self, item, _previous=None):
        if item is None:
            self.sheet.clear()
            return
        path = self.char_path(item)
        suffix = path.suffix.lower()
        try:
            if suffix == '.md':
                self.sheet.setMarkdown(path.read_text(encoding='utf-8'))
            elif suffix in TEXTS:
                self.sheet.setPlainText(path.read_text(encoding='utf-8'))
            elif suffix in IMAGES:
                self.sheet.setHtml(f'<img src="{QUrl.fromLocalFile(str(path)).toString()}" width="320">')
            else:
                self.sheet.setPlainText('Doble clic para abrirla con su programa.')
        except (OSError, UnicodeDecodeError) as error:
            self.sheet.setPlainText(f'No se puede leer: {error}')

    # ---------- proyectos ----------

    def new_project(self):
        name, ok = QInputDialog.getText(self, 'Nuevo proyecto', 'Nombre de la sesión:')
        name = name.strip().replace('/', '-')
        if not ok or not name:
            return False
        folder = PROJECTS / f'{name}.mesa'
        if folder.exists():
            QMessageBox.warning(self, 'Nuevo proyecto', f'Ya hay un proyecto llamado «{name}».')
            return False
        try:
            self.load(Project.create(folder))
        except OSError as error:
            QMessageBox.warning(self, 'Nuevo proyecto', f'No se pudo crear: {error}')
            return False
        return True

    def open_project(self):
        PROJECTS.mkdir(exist_ok=True)
        folder = QFileDialog.getExistingDirectory(self, 'Abrir proyecto (carpeta .mesa)', str(PROJECTS))
        if not folder:
            return
        try:
            self.load(Project(folder))
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, 'Abrir proyecto', f'Esa carpeta no es un proyecto de la mesa.\n{error}')

    def load(self, project):
        self.project = None  # que vaciar las listas no guarde un proyecto vacío
        self.slides.clear()
        self.chars.clear()
        self.scenes.clear()
        self.project = project
        for scene in project.scenes:
            self.add_slide(scene)
        for rel in project.characters:
            self.add_character(rel)
        self.setWindowTitle(f'{project.folder.stem} · Mesa de juego')
        self.slides.setCurrentRow(0 if project.scenes else -1)
        self.show_scene()

    def save(self):
        """Guardado automático en cada cambio: en mitad de la partida no hay que acordarse de guardar."""
        if not self.project:
            return
        self.project.scenes = [self.scenes[self.slides.item(i).data(Qt.ItemDataRole.UserRole)]
                               for i in range(self.slides.count())]
        self.project.characters = [self.chars.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.chars.count())]
        try:
            self.project.save()
        except OSError as error:
            self.statusBar().showMessage(f'No se pudo guardar: {error}')

    def import_into(self, title, file_filter, sub):
        if not self.project and not self.new_project():
            return []
        files, _ = QFileDialog.getOpenFileNames(self, title, str(Path.home()), file_filter)
        imported = []
        for f in files:
            try:
                imported.append(self.project.import_file(f, sub))
            except OSError as error:
                QMessageBox.warning(self, title, f'No se pudo copiar {f}: {error}')
        return imported

    def import_images(self):
        imported = self.import_into('Importar imágenes', IMAGE_FILTER, 'imagenes')
        for rel in imported:
            self.add_slide(new_scene(rel))
        if imported:
            self.save()
            self.slides.setCurrentRow(self.slides.count() - len(imported))

    def import_characters(self):
        for rel in self.import_into('Importar fichas de personaje', 'Fichas (*.pdf *.md *.txt *.json *.png *.jpg '
                                    '*.jpeg *.webp);;Todos los archivos (*)', 'personajes'):
            self.add_character(rel)
        self.save()

    def closeEvent(self, event):
        self.projector.close()
        super().closeEvent(event)


def sway(command):
    """Orden a Sway; True si se cumplió. Si falla, el proyector se queda donde esté (nunca rompe el programa)."""
    try:
        result = subprocess.run(['swaymsg', '-r', command], capture_output=True, text=True, timeout=3, check=False)
        return all(r.get('success') for r in json.loads(result.stdout))
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return False


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Mesa de juego')
    theme = load_theme()
    apply_palette(app, theme[0])
    window = Mesa(theme)
    window.show()
    if len(sys.argv) > 1:
        window.load(Project(sys.argv[1]))
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
