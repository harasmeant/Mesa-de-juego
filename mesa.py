#!/usr/bin/env python3
"""Mesa de juego: proyectos de sesión con escenas (fondos para el proyector, como diapositivas),
parámetros de música para la IA y fichas de personaje.

Un proyecto es una carpeta Nombre.mesa/ con proyecto.json, imagenes/ y personajes/.
Los archivos importados se copian dentro, así el proyecto se puede mover entero."""
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import zlib
from datetime import datetime
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

from PySide6.QtCore import (QElapsedTimer, QStandardPaths, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSettings, QSize, Qt, QTimer, QUrl,
                            QVariantAnimation)
from PySide6.QtGui import (QAction, QBrush, QColor, QCursor, QDesktopServices, QFont, QGuiApplication, QIcon, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPalette, QIntValidator, QKeySequence, QPen, QPixmap, QShortcut, QTextBlockFormat, QTextCharFormat,
                           QTextCursor, QTextDocument)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDockWidget,
                               QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QSlider, QSpinBox, QStackedWidget, QTextBrowser, QToolButton, QVBoxLayout,
                               QWidget)

# Empaquetado (PyInstaller) los recursos van en _MEIPASS y las sesiones en Documentos; si no, junto al programa.
# En Android (la app del jugador) solo se puede escribir en la carpeta de datos de la app.
FROZEN = getattr(sys, 'frozen', False)
ANDROID = hasattr(sys, 'getandroidapilevel')
HERE = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
PROJECTS = (Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)) if ANDROID
            else (Path.home() / 'Documents' / 'Mesa de juego') if FROZEN else HERE / 'proyectos')
EXAMPLE = HERE / 'ejemplos' / 'La Marea Hueca.mesa'
DEFAULT_WALLPAPER = HERE / 'recursos' / 'fondo.jpg'  # el fondo de PrOSperus (wallpaper.jpg)
IMAGES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif')
IMAGE_FILTER = 'Imágenes (' + ' '.join('*' + s for s in IMAGES) + ')'
TEXTS = ('.md', '.txt', '.json')
PROJECTOR_TITLE = 'Mesa de juego · proyector'
# Enlace de donaciones (Ko-fi, GitHub Sponsors…). Vacío: no sale el botón «Apoyar el proyecto».
DONATE = ''
REPO = 'https://github.com/harasmeant/Mesa-de-juego'
TAILSCALE_GUIDE = REPO + '/blob/main/GUIA-TAILSCALE.md'
ABOUT = ('<b>Mesa de juego</b><br>© 2026 harasmeant · '
         '<a href="https://github.com/harasmeant/Mesa-de-juego">github.com/harasmeant/Mesa-de-juego</a><br><br>'
         'Código abierto con licencia Apache 2.0: puedes usarla, cambiarla y repartirla, pero tienes que mencionar '
         'el proyecto original e incluir sus archivos LICENSE y NOTICE.<br><br>'
         'Usa Qt for Python (PySide6) y Qt, con licencia LGPL v3: detalles en TERCEROS.md.')
SHARE_WINDOW = 'Ventana para compartir (Discord, Meet…)'
TEMPLATES = HERE / 'recursos' / 'plantillas'  # un .md por tipo de ficha; añadir uno crea un tipo nuevo
# Mods: carpetas con tablas/ y plantillas/ en .md. Solo datos, nunca código: compartirlos no puede hacer daño.
# Los de serie van en recursos/mods; los del usuario (o de la comunidad), en MODS.
BUILTIN_MODS = HERE / 'recursos' / 'mods'
MODS = PROJECTS.parent / 'mods' if FROZEN else HERE / 'mods'

# PrOSperus instalado o, si no, el del repositorio. Sin él: paleta fija y sin filigrana.
for _path in ('/usr/lib/prosperus', str(Path.home() / 'Proyectos/PrOSperus-desktop/desktop')):
    if _path not in sys.path:
        sys.path.append(_path)
try:
    from prosperus.theme_state import current_palette, current_traits, state_dir
except ImportError:
    pass
# Ramas y marco de PrOSperus copiados aquí: la mesa luce igual también sin él (p. ej. en Windows).
from marco import attach_frame
from ramas import _heading, branch, feather_paths, flourish
from red import PUERTO, Servidor, cifra, codigo, comprueba, direcciones, segura, vista

# Sin PrOSperus: su paleta y su estilo de ramas, guardados en recursos/tema.json.
_THEME = json.loads((HERE / 'recursos' / 'tema.json').read_text(encoding='utf-8'))
FALLBACK_TRAITS = _THEME.pop('traits')
FALLBACK = SimpleNamespace(**_THEME)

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


# Estado en vivo de cada ficha (en proyecto.json, no en la ficha: la ficha es el personaje, esto es la partida).
# jugador: usuario que lo lleva (ve siempre su ficha); ven: usuarios que ven la ficha entera ('*' = todos);
# recursos: {nombre: [quedan, máximo]} sacados de la ficha (maná, ki, dados de golpe…).
DEFAULT_STATE = {'mesa': False, 'pg': 10, 'pg_max': 10, 'temp': 0, 'estados': [], 'jugador': '', 'ven': [],
                 'recursos': {}, 'retrato': '', 'color': ''}
CONDITIONS = ['Agarrado', 'Apresado', 'Asustado', 'Aturdido', 'Cegado', 'Derribado', 'Ensordecido', 'Envenenado',
              'Hechizado', 'Incapacitado', 'Inconsciente', 'Invisible', 'Paralizado', 'Petrificado', 'Agotamiento',
              'Concentración', 'Inspiración']
LINK = re.compile(r'\[([^\]]+)\]\(<?([^)>]+\.md)>?\)')


def apply_hp(state, delta):
    """Daño (delta < 0): primero se van los temporales y no baja de 0. Curación: no pasa del máximo."""
    if delta < 0:
        absorbed = min(state['temp'], -delta)
        state['temp'] -= absorbed
        state['pg'] = max(0, state['pg'] + delta + absorbed)
    else:
        state['pg'] = min(state['pg_max'], state['pg'] + delta)


def relations(text):
    """Enlaces de una ficha a otras: [(archivo, etiqueta)]. La etiqueta es lo que va delante del enlace en su
    línea; lo de detrás es detalle para la ficha: «- Bruja de [Ysmerath](<Ysmerath.md>): le debe…» → 'Bruja de'."""
    found = []
    for line in text.splitlines():
        for m in LINK.finditer(line):
            label = LINK.sub(r'\1', line[:m.start()]).replace('*', '').strip(' -:·,')
            found.append((unquote(Path(m.group(2)).name), label))
    return found


def thue_morse(k):
    """0 1 1 0 1 0 0 1…: la sucesión ABBA BAAB."""
    return bin(k).count('1') % 2


# Tablas de reparto justo de turnos (Stand-up Maths) para 2 a 24 personas: {n: filas}. Cada fila son dos
# rondas (la segunda, la primera al revés); A = la iniciativa más alta, B la siguiente… Con 2 es ABBA BAAB.
FAIR_TURNS = json.loads((HERE / 'recursos' / 'turnos-justos.json').read_text(encoding='utf-8'))


def turn_order(initiatives, round_number):
    """Orden de la ronda según la tabla de turnos justos: así ir el primero se reparte y nadie va siempre
    delante. Empates de iniciativa: por nombre, para que sea estable."""
    ranked = sorted(initiatives, key=lambda rel: (-initiatives[rel], rel))
    n, rows = len(ranked), FAIR_TURNS.get(str(len(ranked)))
    if not rows:
        # shortcut: con más de 24 no hay tabla y se alterna ronda a ronda (ABBA); ampliar las tablas si hace falta
        return ranked[::-1] if thue_morse(round_number - 1) else ranked
    k = (round_number - 1) % (2 * len(rows))  # pasadas las 200 rondas, la tabla vuelve a empezar
    half = rows[k // 2][k % 2 * n:(k % 2 + 1) * n]
    return [ranked[ord(letter) - ord('A')] for letter in half]


class Combat:
    """Rondas y turnos de un combate."""

    def __init__(self, initiatives):
        self.initiatives, self.round, self.turn = dict(initiatives), 1, 0

    def order(self):
        return turn_order(self.initiatives, self.round)

    def current(self):
        return self.order()[self.turn]

    def advance(self):
        """Pasa al siguiente turno; True si empieza una ronda nueva."""
        self.turn += 1
        if self.turn >= len(self.initiatives):
            self.round, self.turn = self.round + 1, 0
            return True
        return False

    def sync(self, initiatives):
        """Alguien entra, sale o cambia su iniciativa: el turno sigue con quien lo tenía."""
        current = self.current()
        self.initiatives = dict(initiatives)
        order = self.order()
        self.turn = order.index(current) if current in order else min(self.turn, max(len(order) - 1, 0))


class Volley:
    """Combate simultáneo: cada uno prepara su acción en secreto y, cuando la tienen todos (o lo pide el máster),
    se resuelven todas a la vez. Las rondas cuentan desde la primera acción preparada tras resolver."""

    def __init__(self, rels):
        self.rels, self.round, self.actions, self.resolved = list(rels), 1, {}, False

    def order(self):
        return self.rels

    def current(self):
        return None  # nadie tiene «el turno»: lo tienen todos

    def sync(self, rels):
        self.rels = list(rels)
        self.actions = {rel: a for rel, a in self.actions.items() if rel in self.rels}

    def prepare(self, rel, action):
        """Guarda (o cambia) la acción de rel; True si con ella empieza una ronda nueva."""
        new = self.resolved
        if new:
            self.round, self.resolved = self.round + 1, False
        self.actions[rel] = action
        return new

    def complete(self):
        return bool(self.rels) and all(rel in self.actions for rel in self.rels)

    def take(self):
        """Las acciones preparadas, en el orden de la mesa, y la ronda queda resuelta."""
        actions = [(rel, self.actions[rel]) for rel in self.rels if rel in self.actions]
        self.actions, self.resolved = {}, bool(actions) or self.resolved
        return actions


def summary(text):
    """Subtítulo de la ficha: la primera línea tras el título, hasta el primer «·» y sin su etiqueta.
    «**Clase y nivel:** Guerrera 3 · …» → 'Guerrera 3'; «*El Obispo Gris · humano*» → 'El Obispo Gris'."""
    for line in text.splitlines():
        line = line.replace('*', '').strip()
        if line and not line.startswith(('#', '|', '-', '>')):
            first = line.split('·')[0]
            return first.split(':', 1)[-1].strip()
    return ''


# Aspecto según la cabecera de la ficha (antes del primer «## »): (palabras, color, adornos de sus ramas).
# Primero el tipo de criatura, luego la clase; la especie añade un adorno.
MOTIFS = [(r'no muert|espectr|fantasm|ahogad', '#4f9e9a', ('zarcillo', 'seta')),
          (r'demonio|diablo|infernal|dragón', '#c8423b', ('destello', 'greca')),
          (r'guerrer|bárbar|caballer', '#b5493c', ('rombo', 'greca')),
          (r'paladí|clérig|sacerdot|obisp', '#c9952e', ('lirio', 'destello')),
          (r'bruj|hechicer|nigromant', '#8e62c9', ('pavo', 'destello')),
          (r'\bmag[oa]s?\b', '#4f82c9', ('destello', 'zarcillo')),
          (r'pícar|ladr[oó]n|asesin', '#5f8a74', ('pluma',)),
          (r'druid|explorador|guardabosques', '#5f9a4c', ('hoja', 'seta')),
          (r'\bbard[oa]|juglar', '#c4608f', ('zarcillo', 'pluma')),
          (r'\bmonj', '#cf7a35', ('hoja', 'rombo'))]
SPECIES = [(r'\belf[oa]', 'hoja'), (r'\benan[oa]', 'greca'), (r'\bmedian[oa]', 'seta'), (r'tiefling|tiflin', 'destello'),
           (r'dracónid', 'rombo'), (r'\bgnom', 'zarcillo'), (r'\borc[oa]', 'greca')]


def look(text, state):
    """Aspecto de un personaje: su color (el que eligió el máster o el de su clase), los adornos de sus ramas y su retrato."""
    head = text.split('\n## ')[0].lower()
    color, kinds = '', []
    for words, tone, found in MOTIFS:
        if re.search(words, head):
            color, kinds = tone, list(found)
            break
    kinds += next(([kind] for words, kind in SPECIES if re.search(words, head) and kind not in kinds), [])
    return {'color': state.get('color') or color, 'adornos': kinds, 'retrato': state.get('retrato', ''),
            'dado': state.get('dado')}


def with_ornaments(traits, kinds):
    """Los traits del tema con los adornos de un personaje en sus ramas."""
    if not kinds:
        return traits
    return {**(traits or {}), 'ornaments': [{'kind': k, 'density': .22, 'size': 1, 'opacity': 1, 'angle': 50,
                                             'side': 'ambos'} for k in kinds]}


def portrait(path, size, color):
    """Retrato redondo con un aro de su color, o None si no hay imagen."""
    image = QPixmap(str(path)) if path else QPixmap()
    if image.isNull():
        return None
    image = image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    ring = QRectF(2, 2, size - 4, size - 4)
    clip = QPainterPath()
    clip.addEllipse(ring)
    painter.setClipPath(clip)
    painter.drawPixmap((size - image.width()) // 2, (size - image.height()) // 2, image)
    painter.setClipping(False)
    painter.setPen(QPen(QColor(color), 3))
    painter.drawEllipse(ring)
    painter.end()
    return out


STATS = ('FUE', 'DES', 'CON', 'INT', 'SAB', 'CAR')
PARCHMENT, INK = '#efe4cf', '#2b1d14'
SERIF = ['Alegreya', 'Georgia', 'DejaVu Serif', 'serif']


def stat_table(text):
    """Saca la tabla de atributos (| FUE | DES | …) del texto: (texto sin ella, [(atributo, valor)])."""
    lines = text.splitlines()
    for i, line in enumerate(lines[:-2]):
        cells = [c.strip(' *') for c in line.strip().strip('|').split('|')]
        if line.lstrip().startswith('|') and sum(c.upper() in STATS for c in cells) >= 3:
            values = [c.strip(' *') for c in lines[i + 2].strip().strip('|').split('|')]
            return '\n'.join(lines[:i] + lines[i + 3:]), list(zip(cells, values))
    return text, []


def sheet_header(width, name, subtitle, aspect, folder, traits, stats, seed):
    """Cabecera de la ficha en pergamino: retrato, nombre, subtítulo, remate de ramas con los adornos de su clase
    y los atributos en escudos."""
    color = QColor(aspect.get('color') or '#7a5a3a')
    image = QImage(width, 150 + (84 if stats else 0), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    x, size = 6, 120 if width >= 480 else 84
    picture = portrait(folder / aspect['retrato'], size, color) if folder and segura(aspect.get('retrato')) else None
    if picture:
        painter.drawPixmap(4, 6, picture)
        x = size + 18
    font = QFont()
    font.setFamilies(SERIF)
    font.setBold(True)
    for pixels in range(32, 19, -2):  # el nombre entero si cabe, más pequeño en una columna estrecha
        font.setPixelSize(pixels)
        painter.setFont(font)
        if painter.fontMetrics().horizontalAdvance(name) <= width - x - 6:
            break
    painter.setPen(QColor(INK))
    painter.drawText(QRectF(x, 16, width - x - 6, 44), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                     painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, width - x - 6))
    font.setPixelSize(17)
    font.setBold(False)
    font.setItalic(True)
    painter.setFont(font)
    painter.setPen(color.darker(150))
    painter.drawText(QRectF(x, 62, width - x - 6, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                     painter.fontMetrics().elidedText(subtitle, Qt.TextElideMode.ElideRight, width - x - 6))
    flourish(painter, x, width - 6, 112, color, seed, with_ornaments(traits, aspect.get('adornos')))
    if stats:
        step = min(76, (width - 12) / len(stats))
        left = (width - step * len(stats)) / 2
        for k, (stat, value) in enumerate(stats):
            box = QRectF(left + k * step + 5, 150, step - 10, 78)
            path = shield_path(box)
            painter.fillPath(path, QColor(255, 250, 238))
            painter.strokePath(path, QPen(color.darker(120), 2))
            score, _, mod = value.partition('(')
            font.setItalic(False)
            font.setBold(True)
            font.setPixelSize(12)
            painter.setFont(font)
            painter.setPen(color.darker(160))
            painter.drawText(box.adjusted(0, 8, 0, 0), Qt.AlignmentFlag.AlignHCenter, stat)
            font.setPixelSize(22)
            painter.setFont(font)
            painter.setPen(QColor(INK))
            painter.drawText(box.adjusted(0, 24, 0, 0), Qt.AlignmentFlag.AlignHCenter, score.strip())
            font.setPixelSize(13)
            font.setBold(False)
            painter.setFont(font)
            painter.drawText(box.adjusted(0, 52, 0, 0), Qt.AlignmentFlag.AlignHCenter, mod.strip(' )'))
    painter.end()
    return image


def show_sheet(view, text, name, aspect, folder, traits, extra=''):
    """Ficha .md como pergamino: cabecera pintada, títulos en el color del personaje y el resto en tinta."""
    color = QColor(aspect.get('color') or '#7a5a3a')
    view.setStyleSheet(f'QTextBrowser {{ background: {PARCHMENT}; color: {INK}; border-radius: 8px; }}')
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Link, color.darker(170))
    view.setPalette(palette)
    lines = text.lstrip().split('\n', 1)
    body = lines[1] if lines[0].startswith('# ') and len(lines) > 1 else text  # el título va en la cabecera
    subtitle = summary(body)
    body, stats = stat_table(body)
    view.setMarkdown(linkify(body + extra))
    doc = view.document()
    heading = QTextCharFormat()
    heading.setForeground(color.darker(150))
    heading.setFontFamilies(SERIF)
    link = QTextCharFormat()
    link.setForeground(color.darker(170))
    block = doc.begin()
    while block.isValid():
        if block.blockFormat().headingLevel():
            cursor = QTextCursor(block)
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(heading)
        it = block.begin()
        while not it.atEnd():  # los enlaces, en tinta de su color: el del tema no se lee sobre el pergamino
            fragment = it.fragment()
            if fragment.charFormat().isAnchor():
                cursor = QTextCursor(doc)
                cursor.setPosition(fragment.position())
                cursor.setPosition(fragment.position() + fragment.length(), QTextCursor.MoveMode.KeepAnchor)
                cursor.mergeCharFormat(link)
            it += 1
        block = block.next()
    width = max(260, int(view.viewport().width() - 2 * doc.documentMargin() - 6))
    if not hasattr(view, 'sheet_again'):  # al cambiar de ancho, la cabecera se vuelve a pintar a la medida
        view.sheet_again = SheetResize(view)
        view.viewport().installEventFilter(view.sheet_again)
    view.sheet_again.args, view.sheet_again.width = (view, text, name, aspect, folder, traits, extra), width
    doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl('ficha://cabecera'),
                    sheet_header(width, name, subtitle, aspect, folder, traits, stats, zlib.crc32(name.encode())))
    cursor = QTextCursor(doc)
    cursor.insertBlock()
    cursor.movePosition(QTextCursor.MoveOperation.Start)
    cursor.setBlockFormat(QTextBlockFormat())
    cursor.insertImage('ficha://cabecera')


class SheetResize(QObject):
    """Vuelve a pintar la ficha en pergamino cuando su visor cambia de ancho."""

    def __init__(self, view):
        super().__init__(view)
        self.args, self.width = None, 0

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and self.args:
            view = self.args[0]
            # Con margen: la barra de desplazamiento que aparece o se va no vuelve a pintarla (ni da vueltas).
            if abs(max(260, int(view.viewport().width() - 2 * view.document().documentMargin() - 6)) - self.width) > 24:
                bar = view.verticalScrollBar().value()
                QTimer.singleShot(0, lambda args=self.args: self.args is args and (show_sheet(*args),
                                                                                   view.verticalScrollBar().setValue(bar)))
        return False


def plain_view(view, markdown):
    """Un visor que enseñó una ficha vuelve al aspecto de siempre (notas)."""
    if hasattr(view, 'sheet_again'):
        view.sheet_again.args = None
    view.setStyleSheet('')
    view.setPalette(QPalette())
    view.setMarkdown(markdown)


DICE = (4, 6, 8, 10, 12, 20, 100)
SKINS = HERE / 'recursos' / 'dados'  # pieles de los dados: un .json cada una (ver LEEME.md y _plantilla.json)
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')
SHAPES = ('', 'prisma', 'bala')  # '' = el dado de siempre; prisma y bala son alargados y ruedan sobre su eje


def skin_ok(data):
    """Piel de dado limpia (viene de un archivo o de la red): {nombre, relleno, relleno2, borde, numero, grosor} o None."""
    if not isinstance(data, dict):
        return None
    out = {k: str(data.get(k, '')) for k in ('relleno', 'relleno2', 'borde', 'numero')}
    grosor = data.get('grosor', 2)
    if not all(HEX.match(out[k]) for k in ('relleno', 'borde', 'numero')) or (out['relleno2'] and not HEX.match(out['relleno2'])) \
            or isinstance(grosor, bool) or not isinstance(grosor, (int, float)) or not 0 <= grosor <= 6 \
            or data.get('forma', '') not in SHAPES:
        return None
    return out | {'forma': data.get('forma', ''), 'nombre': ' '.join(str(data.get('nombre', '')).split())[:40] or 'Sin nombre', 'grosor': grosor}


def load_skins(folder=SKINS):
    """Las pieles de recursos/dados por nombre; las que empiezan por _ son plantillas y las que fallan no salen."""
    out = {}
    for path in sorted(Path(folder).glob('*.json')):
        try:
            skin = None if path.name.startswith('_') else skin_ok(json.loads(path.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
        if skin:
            out[skin['nombre']] = skin
    return out


def skin_icon(skin, colors):
    """Un dado parado con la piel, para las listas «Mis dados»."""
    image = QPixmap(48, 48)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = .42 if skin.get('forma') else .7
    painter.scale(scale, scale)
    centre = QPointF(24 / scale, 24 / scale)
    paint_die(painter, {'from': centre, 'to': centre, 'sides': 20, 'value': 20, 'crit': None, 'label': '', 'seed': 0,
                        'skin': skin}, Effects.ROLL, 1, colors)
    painter.end()
    return QIcon(image)
WIKILINK = re.compile(r'\[\[([^\]\n|#]+)(?:#[^\]\n|]*)?(?:\|([^\]\n]*))?\]\]')  # [[Nota]], [[Nota|texto]] (como PrOSperus)
DICE_EXPR = re.compile(r'^(\d*)d(\d+)([+-]\d+)?$')


def wikilinks(text):
    """Notas a las que enlaza un texto con [[…]], sin repetir y en orden."""
    return list(dict.fromkeys(m.group(1).strip() for m in WIKILINK.finditer(text)))


def wikilink_labels(text):
    """[(nota, texto de la rama)]: con [[Corvin Hale|lo persigue]] la rama dice «lo persigue»."""
    found = {}
    for m in WIKILINK.finditer(text):
        target = m.group(1).strip()
        if not found.get(target):
            found[target] = (m.group(2) or '').strip()
    return list(found.items())


INSIDE = re.compile(r'^##\s*Dentro\s*$', re.I | re.M)
WHERE = re.compile(r'^\s*[-*]?\s*Está en\s*:(.*)$', re.I | re.M)


def bags(notes):
    """Bolsas (mochilas, bolsas de contención, un armario…): las notas con «## Dentro».
    {bolsa: (dónde está, [objetos])}: dónde, el [[enlace]] de «- Está en: [[…]]» (un personaje, otra bolsa o un sitio);
    objetos, las líneas «- …» de «## Dentro» ([[Espada larga]] enlaza con la nota del objeto)."""
    found = {}
    for name, text in notes.items():
        inside = INSIDE.search(text)
        if not inside:
            continue
        where = WHERE.search(text)
        place = wikilinks(where.group(1)) if where else []
        items = []
        for line in text[inside.end():].splitlines():
            if line.startswith('#'):
                break
            line = line.strip()
            if line[:2] in ('- ', '* ') and line[2:].strip():
                items.append(line[2:].strip())
        found[name] = (place[0] if place else '', items)
    return found


def holder(bag, found, people):
    """Quién lleva la bolsa (siguiendo bolsas dentro de bolsas), o None si se quedó en un sitio: no está disponible."""
    seen = set()
    while bag in found and bag not in seen:
        seen.add(bag)
        bag = found[bag][0]
    return bag if bag in people else None


def inventory(name, sheet, notes, people):
    """Sección «## Bolsas» para la ficha de name: lo que lleva en cada bolsa, y los objetos que su ficha enlaza
    pero se dejó en una bolsa que no lleva encima (no disponibles)."""
    found = bags(notes)
    carried = [b for b in found if holder(b, found, people) == name]
    lines = []
    for bag in carried:
        where = found[bag][0]
        lines += [f'**[[{bag}]]**' + (f' (dentro de [[{where}]])' if where != name else ''), '']
        lines += [f'- {item}' for item in found[bag][1]] or ['- (vacía)']
        lines.append('')
    have = {t for b in carried for item in found[b][1] for t in wikilinks(item)}
    wanted = set(wikilinks(sheet))
    away = list(dict.fromkeys((t, b) for b in found if b not in carried for item in found[b][1]
                              for t in wikilinks(item) if t in wanted and t not in have))
    if away:
        lines += ['**No lo lleva encima**', ''] + [f'- [[{t}]]: en [[{b}]]' for t, b in away]
    return '\n\n## Bolsas\n\n' + '\n'.join(lines) if lines else ''


def excerpt(text, size=90):
    """Primera línea de contenido de una nota, sin Markdown ni corchetes, para el mapa grande."""
    for line in text.splitlines():
        line = WIKILINK.sub(lambda m: (m.group(2) or m.group(1)).strip(), line).strip(' -*#>')
        line = line.replace('**', '').replace('*', '')
        if line and not text.lstrip().startswith(f'# {line}'):
            return line if len(line) <= size else line[:size - 1] + '…'
    return ''


def linkify(text):
    """[[Nota|texto]] → enlace pulsable para el visor de Markdown (esquema nota:)."""
    return WIKILINK.sub(lambda m: f'[{(m.group(2) or m.group(1)).strip()}](nota:{QUrl.toPercentEncoding(m.group(1).strip()).data().decode()})',
                        text)


def table_entries(text):
    """Entradas de una tabla aleatoria: cada línea «- …» del .md."""
    return [line[2:].strip() for line in text.splitlines() if line.startswith('- ') and line[2:].strip()]


def expand(text, tables, rng=random, depth=0):
    """Rellena {Otra tabla} con una entrada al azar de esa tabla y {2d6+1} con una tirada.
    Lo que no se reconoce se deja como está; la profundidad corta tablas que se llaman a sí mismas."""
    def fill(m):
        key = m.group(1).strip()
        dice = DICE_EXPR.match(key.replace(' ', ''))
        if dice:
            return str(roll(int(dice.group(1) or 1), int(dice.group(2)), int(dice.group(3) or 0), rng)[1])
        if key in tables and tables[key] and depth < 8:
            return expand(rng.choice(tables[key]), tables, rng, depth + 1)
        return m.group(0)
    return re.sub(r'\{([^{}]+)\}', fill, text)


def load_mods(folders):
    """Tablas y plantillas de cada carpeta de mods: ({nombre: entradas}, {nombre: ruta}, {nombre: mod}).
    Si dos mods traen una tabla con el mismo nombre, gana el último (los del usuario van detrás de los de serie)."""
    tables, templates, origin = {}, {}, {}
    for folder in folders:
        for mod in sorted(p for p in Path(folder).glob('*') if p.is_dir()) if Path(folder).is_dir() else []:
            for path in sorted((mod / 'tablas').glob('*.md')):
                try:
                    tables[path.stem] = table_entries(path.read_text(encoding='utf-8'))
                    origin[path.stem] = mod.name
                except (OSError, UnicodeDecodeError):
                    continue  # un mod roto no tumba la app
            for path in sorted((mod / 'plantillas').glob('*.md')):
                templates[path.stem] = path
    return tables, templates, origin


def roll(count, sides, modifier=0, rng=random):
    """Tira count dados de sides caras y suma el modificador: (tiradas, total)."""
    rolls = [rng.randint(1, sides) for _ in range(count)]
    return rolls, sum(rolls) + modifier


def parse_dice(text):
    """«2d6+3» → (2, 6, 3); None si no es una tirada razonable (hasta 20 dados de 2 a 100 caras)."""
    m = DICE_EXPR.match((text or '').replace(' ', '').lower())
    if not m or not 1 <= int(m.group(1) or 1) <= 20 or not 2 <= int(m.group(2)) <= 100:
        return None
    return int(m.group(1) or 1), int(m.group(2)), int(m.group(3) or 0)


ATTACK_ROW = re.compile(r'^\|\s*([^|]+?)\s*\|\s*([+-]\s*\d+)\s*\|\s*(\d*d\d+(?:\s*[+-]\s*\d+)?)\s*([^|\n]*?)\s*\|', re.M)


def attacks(text):
    """Ataques de la tabla de la ficha («| Espada larga | +5 | 1d8+3 cortante |») → [(arma, bonificador, daño, tipo)]."""
    return [(m[1], int(m[2].replace(' ', '')), m[3].replace(' ', ''), m[4]) for m in ATTACK_ROW.finditer(text)]


def changes(old, new, mine=None):
    """Qué animar entre dos vistas: [(tipo, personaje, texto)] con tipo daño, cura, estado, turno o flecha
    (en flecha, el texto es el objetivo)."""
    out = []
    before, after = (old or {}).get('estado', {}), new.get('estado', {})
    for rel in after.keys() & before.keys():
        delta = after[rel].get('pg', 0) - before[rel].get('pg', 0)
        if delta:
            out.append(('daño' if delta < 0 else 'cura', rel, f'{delta:+d}'))
        was, now = before[rel].get('estados', []), after[rel].get('estados', [])
        out += [('estado', rel, f'+{x}') for x in now if x not in was] + [('estado', rel, f'−{x}') for x in was if x not in now]
    if new.get('turno') and new.get('turno') != (old or {}).get('turno'):
        out.append(('turno', new['turno'], '¡Te toca!' if new['turno'] == mine else f"Turno de {Path(new['turno']).stem}"))
    seen = {tuple(x[:2]) for x in (old or {}).get('flechas', [])}
    out += [('flecha', a, t) for a, t, *_ in new.get('flechas', []) if (a, t) not in seen]
    return out


def bounce(p):
    """Altura (0 a 1) de un dado que bota cada vez menos y se para, para p de 0 a 1."""
    for a, b, h in ((0, .45, 1), (.45, .72, .4), (.72, .88, .15), (.88, 1, .05)):
        if p <= b:
            u = (p - a) / (b - a)
            return h * 4 * u * (1 - u)
    return 0


RESOURCE = re.compile(r'^\s*[-*]\s*\**([^:*\n]+?)\**:\**\s*(\d+)\s*/\s*(\d+)\s*(?:\((corto|largo)\))?', re.M)


def resources(text):
    """Recursos de la ficha: líneas «- Maná: 12/12 (largo)». {nombre: (quedan al empezar, máximo, descanso)};
    el descanso ('corto', 'largo' o '') dice cuál lo recupera (el largo recupera todo)."""
    return {m[1].strip(): (min(int(m[2]), int(m[3])), int(m[3]), m[4] or '') for m in RESOURCE.finditer(text)}


def sync_resources(state, text):
    """Los recursos del estado siguen a la ficha: nuevos con su valor inicial, quitados fuera, nunca sobre el máximo."""
    old = state.get('recursos', {})
    state['recursos'] = {name: [min(old[name][0], top) if name in old else start, top]
                         for name, (start, top, _) in resources(text).items()}


def rest(state, text, kind):
    """Descanso corto o largo: rellena los recursos que recupera; el largo, todos y además los PG."""
    sync_resources(state, text)
    for name, (_, top, recovers) in resources(text).items():
        if kind == 'largo' or recovers == 'corto':
            state['recursos'][name][0] = top
    if kind == 'largo':
        state['pg'] = state['pg_max']


def armor(text):
    """Clase de armadura escrita en la ficha («**Clase de armadura:** 18 (…)» → '18'); '' si no la pone."""
    m = re.search(r'Clase de armadura:\**\s*(\d+)', text)
    return m.group(1) if m else ''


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
        self.state = dict(data.get('estado', {}))
        self.note_pos = dict(data.get('notas_pos', {}))  # {nota: [fx, fy]} en el mapa de notas
        # Cuentas de los jugadores {usuario: contraseña cifrada} y la del máster (cifrada; '' = sin contraseña).
        # Al espejo de un jugador nunca llegan: solo ve lo que el máster deja ver.
        self.players = dict(data.get('jugadores', {}))
        self.note_view = dict(data.get('notas_ven', {}))  # {nota: usuarios que la ven ('*' = todos)}
        # Ramas que el máster enseña aparte de su ficha: {«origen>destino»: usuarios} (las relaciones son secretas
        # salvo para quien ve la ficha donde están escritas).
        self.link_view = dict(data.get('ramas_ven', {}))
        self.master_key = data.get('master', '')
        # Identificador de la mesa (va en su código) y llaves de «recordar» de cada jugador {usuario: [huellas]}.
        self.ident = data.get('id') if re.fullmatch(r'[0-9a-f]{8}', str(data.get('id', ''))) else os.urandom(4).hex()
        self.keys = {k: list(v) for k, v in dict(data.get('llaves', {})).items()}

    def char_state(self, rel):
        state = self.state.setdefault(rel, {})
        for key, value in DEFAULT_STATE.items():
            state.setdefault(key, value.copy() if isinstance(value, (list, dict)) else value)
        return state

    @classmethod
    def create(cls, folder):
        folder = Path(folder)
        for sub in ('imagenes', 'personajes'):
            (folder / sub).mkdir(parents=True, exist_ok=True)
        (folder / 'proyecto.json').write_text('{"version": 1}', encoding='utf-8')
        return cls(folder)

    def save(self):
        data = {'version': 1, 'escenas': self.scenes, 'personajes': self.characters, 'estado': self.state,
                'notas_pos': self.note_pos, 'jugadores': self.players, 'master': self.master_key, 'notas_ven': self.note_view,
                'ramas_ven': self.link_view, 'id': self.ident, 'llaves': self.keys}
        write_atomic(self.folder / 'proyecto.json', json.dumps(data, ensure_ascii=False, indent=2))

    def free_path(self, sub, name):
        """Ruta dentro de sub/ que no pisa otro archivo del mismo nombre (taberna.png, taberna_2.png…)."""
        name = Path(name)
        (self.folder / sub).mkdir(exist_ok=True)  # git no guarda carpetas vacías (p. ej. en ejemplos/)
        target, n = self.folder / sub / name.name, 2
        while target.exists():
            target, n = self.folder / sub / f'{name.stem}_{n}{name.suffix}', n + 1
        return target

    def import_file(self, source, sub):
        """Copia el archivo dentro del proyecto; devuelve su ruta relativa."""
        target = self.free_path(sub, Path(source).name)
        shutil.copy2(source, target)
        return f'{sub}/{target.name}'

    def new_character(self, template, name):
        """Ficha nueva a partir de una plantilla; {nombre} se cambia por el nombre. Devuelve su ruta relativa."""
        target = self.free_path('personajes', name.replace('/', '-') + '.md')
        target.write_text(Path(template).read_text(encoding='utf-8').replace('{nombre}', name), encoding='utf-8')
        return f'personajes/{target.name}'

    def path(self, rel):
        return self.folder / rel


def write_atomic(path, text):
    """Atómico: un corte no deja el archivo a medias."""
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text, encoding='utf-8')
    tmp.replace(path)


def load_theme():
    """Con PrOSperus en marcha: su paleta, sus ramas y el fondo del proyecto que tiene abierto.
    Si no: los de recursos/ (tema.json y fondo.jpg), copiados de PrOSperus."""
    try:
        directory = state_dir()
        data = json.loads((directory / 'theme.json').read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError
    except (NameError, OSError, TypeError, ValueError):
        return FALLBACK, FALLBACK_TRAITS, DEFAULT_WALLPAPER, False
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
    QListWidget#roster::item {{ background: {rgba(c.card, 235)}; border: 1px solid {c.border}; border-radius: 8px;
        padding: 8px; margin: 3px 0; }}
    QListWidget#roster::item:selected {{ border: 1px solid {c.accent}; }}
    QListWidget#minis::item {{ background: {rgba(c.card, 235)}; border: 1px solid {c.border}; border-radius: 8px;
        margin: 4px 0; padding: 0; }}
    QListWidget#minis::item:selected {{ border: 1px solid {c.accent}; }}
    QFrame#card {{ background: {rgba(c.card, 235)}; border: 1px solid {c.accent}; border-radius: 10px; }}
    QFrame#card QPushButton {{ max-width: 34px; }}
    QFrame#card[turno="true"] {{ border: 3px solid {c.text}; background: {rgba(c.hover, 245)}; }}
    QFrame#card QLabel {{ background: transparent; }}
    QProgressBar {{ background: {c.base}; border: 1px solid {c.border}; border-radius: 5px; text-align: center; }}
    QProgressBar::chunk {{ background: {rgba(c.accent, 150)}; border-radius: 4px; }}
    QMenuBar::item:selected, QMenu::item:selected {{ background: {c.hover}; }}
    """


def apply_palette(app, c):
    """Fondo de diálogos y paneles sueltos (las hojas de estilo solo pintan dentro)."""
    pal = app.palette()
    for role, color in ((QPalette.ColorRole.Window, c.base), (QPalette.ColorRole.Base, c.card),
                        (QPalette.ColorRole.Button, c.card), (QPalette.ColorRole.Highlight, c.hover),
                        (QPalette.ColorRole.WindowText, c.text), (QPalette.ColorRole.Text, c.text),
                        (QPalette.ColorRole.ButtonText, c.text), (QPalette.ColorRole.Link, c.accent),
                        (QPalette.ColorRole.LinkVisited, c.accent)):
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(c))


class StagePainting:
    """Imagen ajustada. Vista previa y proyector pintan igual: lo que ves es lo que sale.
    El proyector rellena de negro lo que no cubre la imagen; la vista previa lo deja ver el fondo de la app."""
    letterbox = True

    def __init__(self):
        super().__init__()
        self.pixmap, self.old, self.path, self.fade = QPixmap(), QPixmap(), None, 1.0
        # Cambio de escena con fundido: la vieja se va mientras entra la nueva.
        self.fader = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=450)
        self.fader.valueChanged.connect(self.set_fade)
        self.dice, self.dice_colors, self.clock = [], None, QElapsedTimer()
        self.clock.start()
        self.dice_timer = QTimer(self, interval=16)
        self.dice_timer.timeout.connect(self.dice_tick)

    def throw(self, sides, results, label, colors, skin=None):
        """Los dados también ruedan sobre la escena, desde el centro, en un lienzo de 1280 × 720
        que se ajusta a la imagen: salen igual en la vista previa y en el proyector."""
        self.dice_colors, now = colors, self.clock.elapsed()
        self.dice += [d | {'t0': now} for d in dice(QPointF(640, 360), 1280, 720, sides, results, label, skin)]
        self.dice_timer.start()

    def dice_tick(self):
        life = Effects.ROLL + Effects.HOLD
        self.dice = [d for d in self.dice if self.clock.elapsed() - d['t0'] < life]
        if not self.dice:
            self.dice_timer.stop()
        self.update()

    def set_fade(self, value):
        self.fade = value
        self.update()

    def show_image(self, path):
        if str(path) != self.path:  # la misma escena otra vez (p. ej. al tocar la música) no se funde
            self.old, self.path = self.pixmap, str(path)
            self.fader.start()
        self.pixmap = QPixmap(str(path))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.letterbox:
            painter.fillRect(self.rect(), Qt.GlobalColor.black)
        for pixmap, opacity in ((self.old, 1 - self.fade), (self.pixmap, self.fade)):
            if not pixmap.isNull() and opacity > 0:
                size = pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
                painter.setOpacity(opacity)
                painter.drawPixmap(QRect((self.width() - size.width()) // 2, (self.height() - size.height()) // 2,
                                         size.width(), size.height()), pixmap)
        if self.dice:
            painter.setOpacity(1)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            scale = min(self.width() / 1280, self.height() / 720)
            painter.translate((self.width() - 1280 * scale) / 2, (self.height() - 720 * scale) / 2)
            painter.scale(scale, scale)
            life, now = Effects.ROLL + Effects.HOLD, self.clock.elapsed()
            for d in self.dice:
                t = now - d['t0']
                paint_die(painter, d, t, min(1.0, (life - t) / 400), self.dice_colors)


class Stage(StagePainting, QWidget):
    """Vista previa: solo tan alta como pide la imagen a su ancho (sin barras negras); lo que sobra, para notas y dados."""
    letterbox = False

    def show_image(self, path):
        super().show_image(path)
        self.fit()

    def resizeEvent(self, event):
        self.fit()

    def fit(self):
        if not self.pixmap.isNull():
            self.setMaximumHeight(max(180, round(self.width() * self.pixmap.height() / self.pixmap.width())))


class TableScene(StagePainting, QWidget):
    """Modo mesa: la escena a pantalla completa en la ventana del máster, que es lo que se proyecta sobre la mesa."""


class TableBar(QFrame):
    """Barra del modo mesa: sale al acercarse al borde de arriba (o al tocar ☰) y se esconde sola a los 4 s."""

    def __init__(self, parent):
        super().__init__(parent, objectName='tablebar')
        self.setStyleSheet('QFrame#tablebar { background: rgba(20, 15, 12, 225); border: 1px solid #6b5a48;'
                           ' border-radius: 12px; } QPushButton, QToolButton { font-size: 17px; min-height: 40px;'
                           ' padding: 0 12px; } QLabel { font-size: 15px; background: transparent; }')
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(10, 6, 10, 6)
        self.hint = QLabel()
        self.hider = QTimer(self, singleShot=True, interval=4000)
        self.hider.timeout.connect(self.maybe_hide)

    def add(self, text, slot, tip=''):
        button = QPushButton(text, toolTip=tip)
        button.clicked.connect(lambda: (slot(), self.wake()))
        self.row.addWidget(button)
        return button

    def wake(self, text=None):
        """Sale (o sigue) unos segundos más; text: un aviso corto en la propia barra."""
        if text is not None:
            self.hint.setText(text)
        parent = self.parentWidget()
        self.setMaximumWidth(parent.width() - 20)
        self.adjustSize()
        self.move((parent.width() - self.width()) // 2, 10)
        self.show()
        self.raise_()
        self.hider.start()

    def maybe_hide(self):
        if QApplication.activePopupWidget() or self.underMouse():  # con un menú abierto o el ratón encima, no
            self.hider.start()
            return
        self.hint.setText('')
        self.hide()


class Projector(StagePainting, QOpenGLWidget):
    """Ventana del proyector, pintada con OpenGL: la imagen se escala en la gráfica, no en la CPU.
    Es la misma gráfica con la que compone Sway, que la lleva a la salida (el HDMI cuelga de la NVIDIA)."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(PROJECTOR_TITLE)
        self.setCursor(Qt.CursorShape.BlankCursor)  # sin puntero encima del mapa


def shield_path(r):
    """Escudo heráldico dentro del rectángulo r."""
    path = QPainterPath(r.topLeft())
    path.quadTo(QPointF(r.center().x(), r.top() + 6), r.topRight())
    path.lineTo(r.right(), r.top() + r.height() * .45)
    path.quadTo(QPointF(r.right(), r.top() + r.height() * .8), QPointF(r.center().x(), r.bottom()))
    path.quadTo(QPointF(r.left(), r.top() + r.height() * .8), QPointF(r.left(), r.top() + r.height() * .45))
    path.closeSubpath()
    return path


class Shield(QLineEdit):
    """Escudo de iniciativa: se escribe encima."""

    def __init__(self, colors, state, on_change):
        super().__init__(state.get('ini', ''), alignment=Qt.AlignmentFlag.AlignCenter, maxLength=3)
        self.colors = colors
        self.setValidator(QIntValidator(-9, 99, self))
        self.setFixedSize(48, 56)
        self.setToolTip('Iniciativa')
        self.setStyleSheet('QLineEdit { background: transparent; border: none; padding: 0 0 10px 0;'
                           ' font-size: 18px; font-weight: bold; }')
        self.state, self.on_change = state, on_change
        self.textChanged.connect(self.store)

    def store(self, text):
        self.state['ini'] = text
        self.on_change()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = shield_path(QRectF(self.rect()).adjusted(3, 3, -3, -2))
        painter.fillPath(path, QColor(self.colors.base))
        painter.strokePath(path, QPen(QColor(self.colors.accent), 2))
        painter.end()
        super().paintEvent(event)


class Card(QFrame):
    """Ficha en la mesa: vida y estados en vivo. Se arrastra por el fondo de la tarjeta."""

    def __init__(self, board, rel, state, on_change, on_open):
        super().__init__(board)
        self.rel, self.state, self.on_change, self.grab, self.home = rel, state, on_change, None, QPoint()
        self.board, self.portrait_key = board, None
        self.setObjectName('card')
        self.setMinimumWidth(250)
        self.setMaximumWidth(250)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        lay = QVBoxLayout(self)
        lay.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)  # crece con sus estados y enlaces
        top = QHBoxLayout()
        self.portrait = QLabel(visible=False)
        top.addWidget(self.portrait)
        self.title = QLabel(f'<a href="{rel}" style="color: {board.colors.text}; text-decoration: none;">'
                            f'<b>{Path(rel).stem}</b></a>', wordWrap=True, objectName='title')
        self.title.linkActivated.connect(on_open)
        top.addWidget(self.title, 1)
        lay.addLayout(top)
        self.bar = QProgressBar()
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.controls = []  # lo que el jugador no toca: en su app se esconde
        self.amount = QLineEdit(placeholderText='-5 daño · 3 cura')
        self.controls.append(self.amount)
        self.amount.returnPressed.connect(self.apply_amount)
        for text, delta in (('−1', -1), ('+1', 1)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, d=delta: self.hp(d))
            row.addWidget(button)
            self.controls.append(button)
        row.insertWidget(1, self.amount)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.spins = {}
        for key, text in (('pg_max', 'Máx'), ('temp', 'Temp')):
            spin = QSpinBox(maximum=999, value=state[key])
            spin.valueChanged.connect(lambda v, k=key: self.set_value(k, v))
            label = QLabel(text, objectName='muted')
            row.addWidget(label)
            row.addWidget(spin)
            self.spins[key] = spin
            self.controls += [label, spin]
        conditions = QToolButton(text='Estados', popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(conditions)
        for name in CONDITIONS:
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name in state['estados'])
            action.toggled.connect(lambda on, n=name: self.toggle(n, on))
        conditions.setMenu(menu)
        top.addWidget(conditions)
        self.controls.append(conditions)
        lay.addLayout(row)
        self.chips = QLabel(wordWrap=True)
        self.links = QLabel(wordWrap=True, objectName='muted')
        self.links.linkActivated.connect(on_open)
        lay.addWidget(self.chips)
        lay.addWidget(self.links)
        self.shield = Shield(board.colors, state, on_change)
        self.shield.setVisible(board.initiative)
        self.shield.setReadOnly(board.readonly)
        lay.addWidget(self.shield, alignment=Qt.AlignmentFlag.AlignHCenter)
        for widget in self.controls:
            widget.setVisible(not board.readonly)
        self.refresh()

    def refresh(self):
        s = self.state
        aspect = self.board.looks.get(self.rel, {})
        key = (aspect.get('retrato'), aspect.get('color'))
        if key != self.portrait_key:
            self.portrait_key = key
            picture = portrait(self.board.folder / key[0], 52, key[1] or self.board.colors.accent) \
                if self.board.folder and segura(key[0]) else None
            self.portrait.setVisible(picture is not None)
            if picture:
                self.portrait.setPixmap(picture)
            self.update()
        self.bar.setMaximum(max(s['pg_max'], 1))
        self.bar.setValue(min(s['pg'], s['pg_max']))
        self.bar.setFormat(f"PG {s['pg']}/{s['pg_max']}" + (f" +{s['temp']}" if s['temp'] else '')
                           + (' · ¡caído!' if s['pg'] == 0 and s['pg_max'] else ''))
        self.spins['temp'].blockSignals(True)
        self.spins['temp'].setValue(s['temp'])  # el daño gasta temporales
        self.spins['temp'].blockSignals(False)
        chips = s['estados'] + [f'{name} {left}/{top}' for name, (left, top) in s.get('recursos', {}).items()]
        self.chips.setText(' · '.join(chips))
        self.chips.setVisible(bool(chips))

    def changed(self):
        self.refresh()
        self.on_change()

    def paintEvent(self, event):
        """Encima del fondo de la tarjeta: un velo y un borde de su color, y en la esquina una rama con sus adornos."""
        super().paintEvent(event)
        aspect = self.board.looks.get(self.rel, {})
        if not aspect.get('color') and not aspect.get('adornos'):
            return
        color = QColor(aspect.get('color') or self.board.colors.accent)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        veil = QColor(color)
        veil.setAlpha(30)
        painter.setPen(QPen(color, 2))
        painter.setBrush(veil)
        painter.drawRoundedRect(box, 10, 10)
        vine = QColor(color)
        vine.setAlpha(210)
        corner = QPointF(box.right() - 7, box.bottom() - 7)
        length = min(95.0, box.width() * .38)
        traits, seed = with_ornaments(self.board.traits, aspect.get('adornos')), zlib.crc32(self.rel.encode())
        branch(painter, corner, corner - QPointF(length, 0), 1.8, .5, vine, seed, 2, .06, traits)
        branch(painter, corner, corner - QPointF(0, min(length * .6, box.height() * .5)), 1.8, .5, vine, seed + 1, 2, .06, traits)

    def hp(self, delta):
        apply_hp(self.state, delta)
        self.changed()

    def apply_amount(self):
        try:
            self.hp(int(self.amount.text().replace('−', '-').replace(' ', '')))
            self.amount.clear()
        except ValueError:
            self.amount.selectAll()

    def set_value(self, key, value):
        self.state[key] = value
        if key == 'pg_max':
            self.state['pg'] = min(self.state['pg'], value)
        self.changed()

    def toggle(self, name, on):
        estados = self.state['estados']
        if on and name not in estados:
            estados.append(name)
        elif not on and name in estados:
            estados.remove(name)
        self.changed()

    def mousePressEvent(self, event):
        self.grab = event.position().toPoint()
        self.raise_()

    def mouseMoveEvent(self, event):
        if self.grab is not None:
            parent = self.parentWidget()
            pos = self.mapToParent(event.position().toPoint()) - self.grab
            pos.setX(max(0, min(pos.x(), parent.width() - self.width())))
            pos.setY(max(0, min(pos.y(), parent.height() - self.height())))
            self.move(pos)
            parent.redraw()  # las ramas y las flechas siguen a la tarjeta

    def mouseReleaseEvent(self, event):
        if self.grab is not None:
            self.grab = None
            self.home = self.pos()
            self.state['pos'] = [self.x(), self.y()]
            self.on_change()


ATTACK = QColor('#c8423b')
SECRET = '#8a5cc7'  # violeta: tirada a escondidas
BIG_CARD = ('QFrame#card { border-width: 3px; }'
            ' QLabel, QPushButton, QLineEdit, QSpinBox, QToolButton, QProgressBar { font-size: 17px; }'
            ' QLabel#title { font-size: 22px; } QProgressBar { min-height: 30px; } QPushButton { max-width: 48px; }')


class Overlay(QWidget):
    """Capa de dibujo del combate, por encima de las tarjetas: flechas de ataque, escudos de defensa y
    descripciones. Solo recoge el ratón mientras la herramienta de atacar está puesta."""

    def __init__(self, board):
        super().__init__(board)
        self.board, self.drag = board, None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def centre(self, rel):
        return QPointF(self.board.cards[rel].geometry().center())

    def paintEvent(self, event):
        b = self.board
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        arrows = [(self.centre(a), self.centre(a) + (self.centre(t) - self.centre(a)) * b.growth(a, t))
                  for a, t in b.arrows if a in b.cards and t in b.cards]
        if self.drag and b.current in b.cards:
            arrows.append((self.centre(b.current), QPointF(self.drag)))
        for (start, end), seed in zip(arrows, [zlib.crc32(f'{a}>{t}'.encode()) % 997 for a, t in b.arrows
                                                if a in b.cards and t in b.cards] + [7]):
            arrow(painter, start, end, b.traits, seed)
        for rel in b.defending & b.cards.keys():
            box = QRectF(QPointF(b.cards[rel].geometry().topRight() + QPoint(-22, -16)), QSize(36, 42))
            path = shield_path(box)
            painter.fillPath(path, QColor(b.colors.accent))
            painter.strokePath(path, QPen(QColor(b.colors.base), 2))
        for (a, t), text in b.arrow_labels.items():  # arma y daño, a media flecha, para que lo vea todo el mundo
            if (a, t) in b.arrows and a in b.cards and t in b.cards and b.growth(a, t) >= 1:
                # Más cerca del atacante: si dos se atacan entre sí, sus etiquetas no se tapan.
                b.draw_label(painter, self.centre(a) + (self.centre(t) - self.centre(a)) * .35, text)
        for rel in b.ready & b.cards.keys():  # combate simultáneo: ya tiene su acción preparada
            pill(painter, QPointF(b.cards[rel].geometry().topLeft()) + QPointF(34, -2), '✔ Listo', b.colors)
        for rel, text in b.notes.items():
            if rel in b.cards:
                g = b.cards[rel].geometry()
                y = g.bottom() + 16 if g.bottom() + 32 < self.height() else g.top() - 16  # sin sitio debajo: encima
                b.draw_label(painter, QPointF(g.center().x(), y), text if len(text) <= 60 else text[:59] + '…')

    def mousePressEvent(self, event):
        self.drag = event.position().toPoint()
        self.update()

    def mouseMoveEvent(self, event):
        self.drag = event.position().toPoint()
        self.update()

    def mouseReleaseEvent(self, event):
        self.drag = None
        self.update()
        target = next((rel for rel, card in self.board.cards.items()
                       if card.geometry().contains(event.position().toPoint())), None)
        if target and target != self.board.current:
            self.board.on_attack(target)


GOLD, HEAL = QColor('#d9a93a'), QColor('#4caf6a')
CORNERS = {4: 3, 6: 4, 8: 4, 10: 4, 12: 5, 20: 6, 100: 6}  # silueta de cada dado vista desde arriba


class Effects(QWidget):
    """Animaciones encima de la mesa: dados que botan desde una tarjeta, números que suben y destellos.
    Un solo reloj para todo; se para cuando no queda nada que mover."""
    ROLL, HOLD, GROW = 1300, 2600, 450

    def __init__(self, board):
        super().__init__(board)
        self.board, self.items = board, []
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self, interval=16)
        self.timer.timeout.connect(self.tick)

    def now(self):
        return self.clock.elapsed()

    def add(self, item, life):
        self.items.append(item | {'t0': self.now(), 'life': life})
        self.raise_()
        self.timer.start()

    def tick(self):
        now = self.now()
        self.items = [i for i in self.items if now - i['t0'] < i['life']]
        growing = any(now - t < self.GROW for t in self.board.arrow_birth.values())
        self.update()
        self.board.redraw()
        if not self.items and not growing:
            self.timer.stop()

    def anchor(self, rel):
        card = self.board.cards.get(rel)
        return QPointF(card.geometry().center()) if card else QPointF(self.width() / 2, self.height() / 3)

    def throw(self, rel, sides, results, label, skin=None, rng=random):
        """Un dado por resultado (hasta 6) sale de la tarjeta de rel, bota y se para en su número."""
        for die in dice(self.anchor(rel), self.width(), self.height(), sides, results, label, skin, rng):
            self.add(die, self.ROLL + self.HOLD)

    def float_text(self, rel, text, color, big=False):
        self.add({'kind': 'text', 'rel': rel, 'text': text, 'color': QColor(color), 'big': big}, 2200 if big else 1600)

    def flash(self, rel, color):
        self.add({'kind': 'flash', 'rel': rel, 'color': QColor(color)}, 700)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        now, colors = self.now(), self.board.colors
        for item in self.items:
            t = now - item['t0']
            fade = min(1.0, (item['life'] - t) / 400)
            if item['kind'] == 'flash' and item['rel'] in self.board.cards:
                color = QColor(item['color'])
                color.setAlpha(int(140 * (1 - t / item['life'])))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(QRectF(self.board.cards[item['rel']].geometry()).adjusted(-4, -4, 4, 4), 12, 12)
            elif item['kind'] == 'text':
                p = t / item['life']
                g = self.board.cards[item['rel']].geometry() if item['rel'] in self.board.cards else None
                centre = QPointF(g.center().x(), g.top() + 20) if g else QPointF(self.width() / 2, self.height() / 3)
                centre.setX(max(200, min(centre.x(), self.width() - 200)))  # que no se corte en el borde
                font = painter.font()
                font.setPointSizeF(30 if item['big'] else 18)
                font.setBold(True)
                painter.setFont(font)
                painter.setOpacity(fade)
                box = QRectF(centre.x() - 200, centre.y() - 60 * p - 30, 400, 60)
                painter.setPen(QColor(colors.shade))
                painter.drawText(box.translated(2, 2), Qt.AlignmentFlag.AlignCenter, item['text'])
                painter.setPen(item['color'])
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, item['text'])
                painter.setOpacity(1)
            elif item['kind'] == 'die':
                paint_die(painter, item, t, fade, colors)


def dice(start, width, height, sides, results, label, skin=None, rng=random):
    """Dados que salen de start y se paran dentro de width × height: uno por resultado, hasta 6."""
    out = []
    for k, value in enumerate(results[:6]):
        angle, dist = rng.uniform(0, 2 * math.pi), rng.uniform(140, 260)
        end = start + QPointF(math.cos(angle) * dist, math.sin(angle) * dist)
        end = QPointF(max(50, min(end.x(), width - 50)), max(50, min(end.y(), height - 50)))
        crit = None
        if sides == 20 and len(results) == 1 and value in (1, 20):
            crit = GOLD if value == 20 else ATTACK
        out.append({'kind': 'die', 'from': start, 'to': end, 'sides': sides, 'value': value, 'crit': crit,
                    'label': label if k == 0 else '', 'seed': rng.randrange(1000), 'skin': skin})
    return out


def paint_die(painter, item, t, fade, colors):
    p = min(1.0, t / Effects.ROLL)
    ease = 1 - (1 - p) ** 2
    skin = item.get('skin') or {'relleno': colors.text, 'relleno2': '', 'borde': colors.accent, 'numero': colors.base,
                                'grosor': 2, 'forma': ''}
    long = skin.get('forma') in ('prisma', 'bala')
    pos = item['from'] + (item['to'] - item['from']) * ease - QPointF(0, (25 if long else 110) * bounce(p))
    rolling = p < 1
    face = 1 + (t // 70 + item['seed']) % item['sides'] if rolling else item['value']
    size = 30 * (1.4 if item['crit'] and not rolling else 1)
    if long:
        painter.setOpacity(fade)
        paint_long_die(painter, item, pos, ease, rolling, face, size, skin, colors)
        if not rolling and item['label']:
            pill(painter, pos + QPointF(0, size + 22), item['label'], colors)
        painter.setOpacity(1)
        return
    n = CORNERS.get(item['sides'], 6)
    turn = (1 - p) ** 2 * 900 + (45 if item['sides'] in (8, 10) else 0)
    shape = QPainterPath()
    for k in range(n):
        a = math.radians(turn + 360 * k / n - 90)
        point = pos + QPointF(math.cos(a) * size, math.sin(a) * size)
        shape.moveTo(point) if k == 0 else shape.lineTo(point)
    shape.closeSubpath()
    painter.setOpacity(fade)
    painter.fillPath(shape.translated(3, 4), QColor(0, 0, 0, 90))  # sombra
    fill = QLinearGradient(pos - QPointF(0, size), pos + QPointF(0, size))
    fill.setColorAt(0, QColor(skin['relleno']))
    fill.setColorAt(1, QColor(skin['relleno2'] or skin['relleno']))
    painter.fillPath(shape, QBrush(item['crit']) if item['crit'] and not rolling else QBrush(fill))
    if skin['grosor']:
        painter.strokePath(shape, QPen(QColor(skin['borde']), skin['grosor']))
    font = painter.font()
    font.setPointSizeF(16 if size < 40 else 22)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor(colors.base if item['crit'] and not rolling else skin['numero']))
    painter.drawText(QRectF(pos.x() - size, pos.y() - size, 2 * size, 2 * size), Qt.AlignmentFlag.AlignCenter, str(face))
    if not rolling and item['label']:
        pill(painter, pos + QPointF(0, size + 22), item['label'], colors)
    painter.setOpacity(1)


def paint_long_die(painter, item, pos, ease, rolling, face, size, skin, colors):
    """Dado alargado visto desde arriba: un prisma de 6 caras (con punta si es una bala) que rueda sobre su eje,
    cruzado a la marcha. Las caras pasan por arriba con su luz, frena y se para con una cara arriba y el número en ella."""
    move = item['to'] - item['from']
    heading = math.atan2(move.y(), move.x()) if move.x() or move.y() else math.pi / 2
    radius, half = size * .5, size * 1.35
    tip = radius * 1.25 if skin['forma'] == 'bala' else 0
    turns = 2 + item['seed'] % 3
    phi = (1 - ease) * turns * 2 * math.pi  # vueltas enteras: acaba con la cara 0 justo arriba
    painter.save()
    painter.translate(pos)
    painter.rotate(math.degrees(heading) + 90)  # x: el eje del dado; y: hacia donde rueda
    body = QPainterPath()
    body.addRect(QRectF(-half, -radius, 2 * half, 2 * radius))
    outline = QPainterPath(body)
    if tip:
        nose = QPainterPath(QPointF(half, -radius))
        nose.cubicTo(QPointF(half + tip * .55, -radius), QPointF(half + tip, -radius * .35), QPointF(half + tip, 0))
        nose.cubicTo(QPointF(half + tip, radius * .35), QPointF(half + tip * .55, radius), QPointF(half, radius))
        nose.closeSubpath()
        outline = outline.united(nose)
    painter.fillPath(outline.translated(3, 4), QColor(0, 0, 0, 90))  # sombra
    crit = item['crit'] if item['crit'] and not rolling else None
    base = QColor(crit or skin['relleno'])
    border = QPen(QColor(skin['borde']), skin['grosor']) if skin['grosor'] else Qt.PenStyle.NoPen
    top = None
    for k in range(6):
        theta = (phi + k * math.pi / 3 + math.pi) % (2 * math.pi) - math.pi  # 0 = cara arriba
        light = math.cos(theta)
        if light <= 0:
            continue
        a, b = sorted((radius * math.sin(max(-math.pi / 2, theta - math.pi / 6)),
                       radius * math.sin(min(math.pi / 2, theta + math.pi / 6))))
        band = QRectF(-half, a, 2 * half, b - a)
        painter.fillRect(band, base.darker(int(100 + (1 - light) * 140)))
        if top is None or light > top[0]:
            top = (light, band)
    if tip:
        metal = QColor(crit or skin['relleno2'] or QColor(skin['relleno']).darker(130))
        shine = QLinearGradient(0, -radius, 0, radius)
        shine.setColorAt(0, metal.darker(160))
        shine.setColorAt(.4, metal.lighter(135))
        shine.setColorAt(1, metal.darker(190))
        painter.fillPath(nose, QBrush(shine))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(border)
    for k in range(6):  # aristas entre caras, solo las de arriba
        edge = (phi + k * math.pi / 3 + math.pi / 6 + math.pi) % (2 * math.pi) - math.pi
        if abs(edge) < math.pi / 2:
            y = radius * math.sin(edge)
            painter.drawLine(QPointF(-half, y), QPointF(half, y))
    painter.drawPath(outline)
    if top and top[1].height() > radius * .5:
        font = painter.font()
        font.setPointSizeF(max(8.0, min(top[1].height() * .7, 18.0)))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(colors.base if crit else skin['numero']))
        painter.translate(top[1].center())
        painter.rotate(-math.degrees(heading) - 90)  # el número, derecho para quien mira
        painter.drawText(QRectF(-radius * 1.5, -radius, radius * 3, radius * 2), Qt.AlignmentFlag.AlignCenter, str(face))
    painter.restore()


def arrowhead(tip, angle, size):
    """Punta de flecha de fantasía: hoja ancha con hombros curvos y dos lengüetas que se abren hacia atrás."""
    d = QPointF(math.cos(angle), math.sin(angle))
    n = QPointF(-d.y(), d.x())
    head = QPainterPath(tip)
    # Un solo contorno: punta → hombro → lengüeta → muesca del asta → lengüeta → hombro → punta.
    head.cubicTo(tip - d * size * .3 + n * size * .34, tip - d * size * .62 + n * size * .58, tip - d * size + n * size * .52)
    head.quadTo(tip - d * size * .72 + n * size * .16, tip - d * size * .84)
    head.quadTo(tip - d * size * .72 - n * size * .16, tip - d * size - n * size * .52)
    head.cubicTo(tip - d * size * .62 - n * size * .58, tip - d * size * .3 - n * size * .34, tip)
    head.closeSubpath()
    return head


def arrow(painter, start, end, traits=None, seed=0):
    """Flecha de ataque: el asta es una rama de PrOSperus en rojo (el mismo generador que las relaciones),
    rematada con una punta de fantasía y con plumas en la cola. seed fija la forma: igual en todas las mesas."""
    line = end - start
    length = math.hypot(line.x(), line.y())
    if length < 30:
        return
    size = max(22.0, min(34.0, length * .14))
    unit = line / length
    painter.setPen(Qt.PenStyle.NoPen)
    shadow = QColor(0, 0, 0, 110)
    points = branch(painter, start, end - unit * size * .7, 5.5, 2.6, ATTACK, seed, 2, .14, traits)
    angle = _heading(points, len(points) - 1)
    tip = points[-1] + QPointF(math.cos(angle), math.sin(angle)) * size * .7
    head = arrowhead(tip, angle, size)
    painter.fillPath(head.translated(2, 3), shadow)
    painter.fillPath(head, ATTACK)
    painter.setPen(QPen(QColor(255, 255, 255, 90), 1.2))  # filo: un brillo fino a lo largo de la hoja
    painter.drawLine(tip - QPointF(math.cos(angle), math.sin(angle)) * size * .75, tip)
    painter.setPen(Qt.PenStyle.NoPen)
    back = _heading(points, 1) + math.pi  # la cola mira hacia atrás, por donde sale la flecha
    soft = QColor(ATTACK)
    soft.setAlpha(200)
    for turn in (1, -1):
        vane, _ = feather_paths(points[0], back + turn * .32, size * 1.1, turn)
        painter.fillPath(vane, soft)


class Board(QWidget):
    """Mesa de personajes: las fichas marcadas y, entre ellas, ramas de PrOSperus con su relación."""

    def __init__(self, colors, traits):
        super().__init__()
        self.colors, self.traits, self.cards, self.links, self.initiative = colors, traits, {}, [], False
        self.readonly = False  # en la app del jugador: solo mirar
        self.looks, self.folder = {}, None  # {ficha: aspecto} (color, adornos, retrato) y la carpeta de la partida
        # Combate: quién tiene el turno y lo dibujado en la ronda.
        self.current, self.arrows, self.defending, self.notes, self.on_attack = None, [], set(), {}, None
        self.ready = set()  # combate simultáneo: quién tiene ya su acción preparada
        self.overlay = Overlay(self)
        self.effects = Effects(self)
        self.arrow_birth = {}  # (atacante, objetivo) → cuándo salió la flecha: crece desde el atacante
        self.arrow_labels = {}  # (atacante, objetivo) → «Espada larga · 7 cortante»
        self.setMinimumSize(1100, 700)

    def resizeEvent(self, event):
        self.overlay.setGeometry(self.rect())
        self.effects.setGeometry(self.rect())

    def growth(self, attacker, target):
        born = self.arrow_birth.get((attacker, target))
        return 1.0 if born is None else min(1.0, (self.effects.now() - born) / Effects.GROW)

    def grow_arrow(self, attacker, target):
        self.arrow_birth[(attacker, target)] = self.effects.now()
        self.effects.timer.start()

    def set_attacking(self, on):
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not on)

    def set_current(self, rel):
        """Quien tiene el turno: tarjeta más grande (crece desde su centro), por delante y con halo."""
        self.current = rel
        for card in self.cards.values():
            on = card.rel == rel
            if bool(card.property('turno')) != on:
                centre = card.geometry().center()
                card.setProperty('turno', on)
                card.setStyleSheet(BIG_CARD if on else '')
                card.setMinimumWidth(340 if on else 250)
                card.setMaximumWidth(340 if on else 250)
                card.adjustSize()
                if on:
                    card.home = card.pos()  # al acabar su turno vuelve justo aquí
                    x = max(0, min(centre.x() - card.width() // 2, self.width() - card.width()))
                    y = max(0, min(centre.y() - card.height() // 2, self.height() - card.height()))
                    card.move(x, y)
                else:
                    card.move(card.home)
            if on:
                card.raise_()
        self.overlay.raise_()
        self.effects.raise_()
        self.redraw()

    def redraw(self):
        self.update()
        self.overlay.update()

    def set_cards(self, states, on_change, on_open):
        for card in self.cards.values():
            card.hide()  # deleteLater espera a la siguiente vuelta del bucle: que no asome mientras
            card.deleteLater()
        self.cards = {}
        for rel, state in states:
            card = Card(self, rel, state, on_change, on_open)
            card.adjustSize()
            card.move(QPoint(*state['pos']) if 'pos' in state else self.free_spot(card))
            card.show()
            self.cards[rel] = card
        self.overlay.raise_()
        self.effects.raise_()
        self.set_current(self.current)
        self.set_links(self.links)

    def free_spot(self, card):
        """Primer hueco de la rejilla donde la tarjeta nueva no pisa a ninguna."""
        taken = [c.geometry().adjusted(-10, -10, 10, 10) for c in self.cards.values()]
        for i in range(40):
            spot = QRect(QPoint(20 + i % 4 * 270, 20 + i // 4 * 330), card.size())
            if not any(spot.intersects(t) for t in taken):
                return spot.topLeft()
        return QPoint(20, 20)

    def set_initiative(self, on):
        self.initiative = on
        for card in self.cards.values():
            card.shield.setVisible(on)
        self.redraw()  # las tarjetas cambian de alto: las ramas también

    def set_links(self, links):
        """links: [(origen, destino, etiqueta)] con rutas relativas de fichas."""
        self.links = links
        for rel, card in self.cards.items():
            card.links.setText('<br>'.join(
                f'{label} <a href="{dst}" style="color: {self.colors.accent};">{Path(dst).stem}</a>'.strip()
                for src, dst, label in links if src == rel))
        self.redraw()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.current in self.cards:  # halo detrás de quien tiene el turno
            halo = QColor(self.colors.text)
            painter.setPen(Qt.PenStyle.NoPen)
            for k in range(14, 0, -1):
                halo.setAlpha(int(70 * (1 - k / 14)))
                painter.setBrush(halo)
                painter.drawRoundedRect(QRectF(self.cards[self.current].geometry()).adjusted(-k * 2, -k * 2, k * 2, k * 2),
                                        10 + k * 2, 10 + k * 2)
        color = QColor(self.colors.accent)
        color.setAlpha(190)
        drawn = set()
        for k, (src, dst, label) in enumerate(self.links):
            if src not in self.cards or dst not in self.cards:
                continue
            a = QPointF(self.cards[src].geometry().center())
            b = QPointF(self.cards[dst].geometry().center())
            pair = frozenset((src, dst))
            if pair not in drawn:  # una rama por pareja, aunque las dos fichas se enlacen
                drawn.add(pair)
                aspect = self.looks.get(src, {})  # la rama tiene el color y los adornos de quien la tiende
                tone = QColor(aspect['color']) if aspect.get('color') else QColor(color)
                tone.setAlpha(190)
                branch(painter, a, b, 3.2, 1.4, tone, k, 2, .22, with_ornaments(self.traits, aspect.get('adornos')),
                       QRectF(self.rect()))
            # En el tramo que no tapa ninguna tarjeta, cerca del origen: así se leen las dos direcciones.
            boxes = [card.geometry().adjusted(-10, -10, 10, 10) for card in self.cards.values()]
            free = [t / 40 for t in range(41) if not any(box.contains((a + (b - a) * (t / 40)).toPoint()) for box in boxes)]
            if label and free:
                self.draw_label(painter, a + (b - a) * free[len(free) // 4], label if len(label) <= 30 else label[:29] + '…')

    def draw_label(self, painter, centre, text):
        pill(painter, centre, text, self.colors)


def paint_backdrop(window):
    """Fondo de PrOSperus con un velo oscuro, recortado a la ventana (window.backdrop, .backdrop_cache, .colors)."""
    painter = QPainter(window)
    if window.backdrop.isNull():
        painter.fillRect(window.rect(), QColor(window.colors.base))
        return
    if window.backdrop_cache is None or window.backdrop_cache.size() != window.size():
        scaled = window.backdrop.scaled(window.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                        Qt.TransformationMode.SmoothTransformation)
        image = scaled.copy(QRect((scaled.width() - window.width()) // 2, (scaled.height() - window.height()) // 2,
                                  window.width(), window.height()))
        veil = QPainter(image)
        shade = QColor(window.colors.shade)
        shade.setAlpha(150)
        veil.fillRect(image.rect(), shade)
        veil.end()
        window.backdrop_cache = image
    painter.drawPixmap(0, 0, window.backdrop_cache)


def panel():
    """Recuadro con el fondo de los paneles (como los de la ventana principal)."""
    widget = QWidget(objectName='dock')
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    return widget, QVBoxLayout(widget)


class MiniCard(QWidget):
    """Ficha reducida del panel Personajes: nombre, clase, vida, CA y estados."""

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # el clic es de la lista
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 22, 8)  # a la derecha, sitio para la barra de desplazamiento
        lay.setSpacing(3)
        self.name, self.subtitle, self.bar, self.extra = QLabel(), QLabel(objectName='muted'), QProgressBar(), QLabel()
        self.bar.setFixedHeight(16)
        for widget in (self.name, self.subtitle, self.bar, self.extra):
            lay.addWidget(widget)

    def show_state(self, name, subtitle, ca, state):
        self.name.setText(f'<b>{name}</b>')
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))
        self.bar.setMaximum(max(state['pg_max'], 1))
        self.bar.setValue(min(state['pg'], state['pg_max']))
        self.bar.setFormat(f"PG {state['pg']}/{state['pg_max']}" + (f" +{state['temp']}" if state['temp'] else ''))
        extra = ([f'CA {ca}'] if ca else []) + state['estados']
        self.extra.setText(' · '.join(extra))
        self.extra.setVisible(bool(extra))


def separate(spots, sizes, fixed, bounds, rounds=60):
    """Aparta las etiquetas que se pisan, por el eje en que menos se solapan; las de fixed no se mueven
    y nadie sale de bounds. Devuelve los centros nuevos."""
    spots = dict(spots)
    for _ in range(rounds):
        moved = False
        names = list(spots)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                d = spots[b] - spots[a]
                ox = (sizes[a].width() + sizes[b].width()) / 2 - abs(d.x())
                oy = (sizes[a].height() + sizes[b].height()) / 2 - abs(d.y())
                if ox <= 0 or oy <= 0:
                    continue
                push = QPointF(math.copysign(ox / 2 + 1, d.x() or 1), 0) if ox < oy else \
                    QPointF(0, math.copysign(oy / 2 + 1, d.y() or 1))
                if a in fixed and b in fixed:
                    continue  # las dos colocadas a mano: se respeta
                share = 2 if a in fixed or b in fixed else 1  # si una está fija, la otra se mueve el doble
                if a not in fixed:
                    spots[a] -= push * share
                if b not in fixed:
                    spots[b] += push * share
                moved = True
        for name, p in spots.items():
            w, h = sizes[name].width() / 2, sizes[name].height() / 2
            spots[name] = QPointF(min(max(p.x(), bounds.left() + w), bounds.right() - w),
                                  min(max(p.y(), bounds.top() + h), bounds.bottom() - h))
        if not moved:
            break
    return spots


class NoteMap(QWidget):
    """Mapa de notas a lo PrOSperus: cada nota (y cada personaje al que enlazan) es una etiqueta, y sus
    [[enlaces]] se dibujan con las ramas, con su texto si lo llevan ([[Nota|texto]]). Las etiquetas se
    arrastran y recuerdan su sitio (en fracción del tamaño: el mapa pequeño y el grande comparten posiciones).
    Un clic sin arrastrar abre la nota. Con detail, cada nota enseña además un trozo de su texto."""

    def __init__(self, colors, traits, on_open, on_move, detail=False):
        super().__init__()
        self.colors, self.traits, self.on_open, self.on_move, self.detail = colors, traits, on_open, on_move, detail
        self.nodes, self.edges, self.people, self.current, self.saved, self.texts = [], [], set(), None, {}, {}
        self.boxes, self.drag, self.bags, self.away = {}, None, set(), set()

    def set_graph(self, nodes, edges, people, current, saved, texts, bags=(), away=()):
        """edges: [(origen, destino, texto)]; saved: {nombre: [fx, fy]}; texts: {nombre: extracto};
        bags: las notas que son bolsas (borde dorado); away: bolsas y objetos que nadie lleva encima (apagados)."""
        self.nodes, self.edges, self.people, self.current = nodes, edges, people, current
        self.saved, self.texts, self.bags, self.away = saved, texts, set(bags), set(away)
        self.update()

    def node_size(self, name):
        metrics = self.fontMetrics()
        if self.detail and self.texts.get(name):
            body = metrics.boundingRect(QRect(0, 0, 200, 400), Qt.TextFlag.TextWordWrap, self.texts[name])
            return QSize(224, body.height() + metrics.height() + 22)
        return metrics.boundingRect(name).size() + QSize(30, 18)

    def positions(self):
        """Las colocadas a mano, donde se dejaron; la nota abierta (si no se movió), en el centro;
        el resto en una elipse alrededor. Luego se apartan las que se pisan."""
        w, h = self.width(), self.height()
        c = QPointF(w / 2, h / 2)
        spots = {n: QPointF(self.saved[n][0] * w, self.saved[n][1] * h) for n in self.nodes if n in self.saved}
        fixed = set(spots)
        if self.current in self.nodes and self.current not in spots:
            spots[self.current] = c
            fixed.add(self.current)
        rest = [n for n in self.nodes if n not in spots]
        rx, ry = w / 2 - 110, h / 2 - 40
        step = 2 * math.pi / max(len(rest), 1)
        offset = step / 4 if len(rest) % 4 == 2 else step / 2  # ninguna a la altura del centro: lo taparía
        for k, name in enumerate(rest):
            angle = -math.pi / 2 + offset + step * k
            spots[name] = c + QPointF(math.cos(angle) * rx, math.sin(angle) * ry)
        sizes = {name: self.node_size(name) for name in spots}
        return separate(spots, sizes, fixed, QRectF(self.rect())), sizes

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        spots, sizes = self.positions()
        color = QColor(self.colors.accent)
        color.setAlpha(190)
        for k, (a, b, _) in enumerate(self.edges):
            if a in spots and b in spots:
                branch(painter, spots[a], spots[b], 2.6, 1.1, color, k, 1, .2, self.traits, QRectF(self.rect()))
        for a, b, label in self.edges:
            if label and a in spots and b in spots:
                pill(painter, (spots[a] + spots[b]) / 2, label, self.colors)
        self.boxes = {}
        metrics = painter.fontMetrics()
        for name, centre in spots.items():
            box = QRect(QPoint(), sizes[name])
            box.moveCenter(centre.toPoint())
            pen = QPen(QColor(self.colors.text if name == self.current else GOLD if name in self.bags else self.colors.accent),
                       2 if name == self.current or name in self.bags else 1)
            if name in self.away:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(QColor(self.colors.hover if name in self.people else self.colors.panel))
            painter.drawRoundedRect(box, 8, 8)
            painter.setPen(QColor(self.colors.muted if name in self.away else self.colors.text))
            if self.detail and self.texts.get(name):
                title = box.adjusted(12, 8, -12, 0)
                title.setHeight(metrics.height())
                font = painter.font()
                font.setBold(True)
                painter.setFont(font)
                painter.drawText(title, Qt.AlignmentFlag.AlignLeft, metrics.elidedText(name, Qt.TextElideMode.ElideRight, title.width()))
                font.setBold(False)
                painter.setFont(font)
                painter.setPen(QColor(self.colors.muted))
                painter.drawText(box.adjusted(12, 12 + metrics.height(), -12, -6), Qt.TextFlag.TextWordWrap, self.texts[name])
            else:
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, name)
            if name in self.bags:  # el asa de la bolsa, encima de la etiqueta
                painter.setPen(QPen(GOLD, 2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawArc(QRectF(box.center().x() - 9, box.top() - 8, 18, 16), 0, 180 * 16)
            self.boxes[name] = box
        if not self.nodes:
            painter.setPen(QColor(self.colors.muted))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, 'Enlaza notas con [[Nombre]] y aparecerán aquí.')

    def mousePressEvent(self, event):
        point = event.position().toPoint()
        for name, box in self.boxes.items():
            if box.contains(point):
                self.drag = (name, point, point - box.center(), self.saved.get(name))
                return

    def mouseMoveEvent(self, event):
        if self.drag and self.width() and self.height():
            name, _, offset, _ = self.drag
            centre = event.position().toPoint() - offset
            self.saved[name] = [min(max(centre.x() / self.width(), 0), 1), min(max(centre.y() / self.height(), 0), 1)]
            self.update()

    def mouseReleaseEvent(self, event):
        if not self.drag:
            return
        name, start, _, before = self.drag
        self.drag = None
        if (event.position().toPoint() - start).manhattanLength() < 5:  # un clic, no un arrastre
            if before is None:
                self.saved.pop(name, None)
            else:
                self.saved[name] = before
            self.on_open(name)
        else:
            self.on_move()


def pill(painter, centre, text, colors):
    """Etiqueta redondeada con texto (la de las ramas)."""
    box = painter.fontMetrics().boundingRect(text).adjusted(-7, -3, 7, 3)
    box.moveCenter(centre.toPoint())
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colors.panel))
    painter.drawRoundedRect(box, 6, 6)
    painter.setPen(QColor(colors.accent))
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class Mesa(QMainWindow):
    def __init__(self, theme):
        super().__init__()
        self.theme, (self.colors, self.traits, wallpaper, _) = theme, theme
        self.backdrop, self.backdrop_cache = QPixmap(str(wallpaper)), None
        self.server, self.player, self.code_address = None, None, ''
        self.share_timer = QTimer(self, singleShot=True, interval=200)  # varios cambios seguidos, un solo envío
        self.share_timer.timeout.connect(self.publish)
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
        self.chars_dock.setMinimumWidth(340)
        self.subtitles, self.armors, self.popup = {}, {}, None
        self.build_board_page()
        self.build_notes_page()
        self.build_table_mode()
        self.build_menus()
        self.resizeDocks([self.scenes_dock, self.chars_dock], [300, 430], Qt.Orientation.Horizontal)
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
        """Dos caras en la misma ventana: el mapa (vista previa, notas y dados) y la mesa de personajes (F6)."""
        center = QWidget()
        lay = QVBoxLayout(center)
        lay.addWidget(self.preview, 3)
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
        self.board_button = QPushButton('Mesa de personajes (F6)')
        self.notes_button = QPushButton('Mapa de notas (F7)')
        row.addStretch()
        row.addWidget(QLabel('Pantalla:'))
        row.addWidget(self.screens)
        row.addWidget(self.project_button)
        row.addWidget(self.board_button)
        row.addWidget(self.notes_button)
        row.addStretch()
        lay.addLayout(row)
        tools = QHBoxLayout()
        tools.addWidget(self.build_notes(), 1)
        tools.addWidget(self.build_tables())
        tools.addWidget(self.build_dice())
        lay.addLayout(tools, 1)
        self.stack = QStackedWidget()
        self.stack.addWidget(center)
        self.setCentralWidget(self.stack)

    def build_dice(self):
        box, lay = panel()
        box.setFixedWidth(320)
        lay.addWidget(QLabel('<b>Dados</b>'))
        row = QHBoxLayout()
        self.dice_count = QSpinBox(minimum=1, maximum=20, suffix=' dados', focusPolicy=Qt.FocusPolicy.ClickFocus)
        self.dice_mod = QSpinBox(minimum=-20, maximum=20, prefix='mod ', focusPolicy=Qt.FocusPolicy.ClickFocus)
        row.addWidget(self.dice_count)
        row.addWidget(self.dice_mod)
        lay.addLayout(row)
        grid = QGridLayout()
        for k, sides in enumerate(DICE):
            button = QPushButton(f'd{sides}', focusPolicy=Qt.FocusPolicy.NoFocus)  # ←/→ siguen pasando escena
            button.clicked.connect(lambda _=False, n=sides: self.roll_dice(n))
            grid.addWidget(button, k // 4, k % 4)
        lay.addLayout(grid)
        self.dice_box = box
        self.skins = load_skins()
        self.dice_skin = QComboBox(focusPolicy=Qt.FocusPolicy.NoFocus, toolTip='Piel de tus dados (recursos/dados)')
        self.dice_skin.setIconSize(QSize(28, 28))
        for name, skin in self.skins.items():
            self.dice_skin.addItem(skin_icon(skin, self.colors), name)
        self.dice_skin.setCurrentText(QSettings('mesa-de-juego', 'mesa').value('dado', 'Clásico'))
        self.dice_skin.currentTextChanged.connect(lambda name: QSettings('mesa-de-juego', 'mesa').setValue('dado', name))
        lay.addWidget(self.dice_skin)
        self.dice_secret = QPushButton(checkable=True, focusPolicy=Qt.FocusPolicy.NoFocus, objectName='secret',
                                       toolTip='Pulsado: la tirada solo la ves tú, sin dados en la escena ni para los jugadores')
        self.dice_secret.toggled.connect(self.show_secret)
        lay.addWidget(self.dice_secret)
        self.dice_result = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.dice_result.setStyleSheet('font-size: 30px; font-weight: bold;')
        self.dice_detail = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, objectName='muted', wordWrap=True)
        self.dice_history = QListWidget()
        for widget in (self.dice_result, self.dice_detail, self.dice_history):
            lay.addWidget(widget)
        self.show_secret(False)
        return box

    def show_secret(self, on):
        """Que se vea de lejos si se tira a escondidas: botón, borde del panel y número en violeta."""
        self.dice_secret.setText('🤫  A ESCONDIDAS · solo lo ves tú' if on else '👁  A la vista de todos')
        self.dice_box.setStyleSheet(
            f'QWidget#dock {{ border: 2px dashed {SECRET}; }}'
            f'QPushButton#secret {{ background: {SECRET}; color: white; font-weight: bold; border: 1px solid white;'
            f' border-radius: 6px; padding: 6px; }}'
            if on else '')
        self.dice_result.setStyleSheet(f"font-size: 30px; font-weight: bold;{f' color: {SECRET};' if on else ''}")

    def roll_dice(self, sides):
        count, mod = self.dice_count.value(), self.dice_mod.value()
        rolls, total = roll(count, sides, mod)
        name = f"{count}d{sides}{f'{mod:+d}' if mod else ''}"
        special = ' · ¡crítico!' if (count, sides, rolls[0]) == (1, 20, 20) else \
            ' · pifia' if (count, sides, rolls[0]) == (1, 20, 1) else ''
        detail = ' + '.join(map(str, rolls)) + (f' {mod:+d}' if mod else '')
        self.dice_result.setText(str(total))
        self.dice_detail.setText(f'{name}: {detail}{special}')
        if self.dice_secret.isChecked():
            self.dice_history.insertItem(0, f'🤫 {name} → {total}{special}')
            self.dice_history.item(0).setForeground(QColor(SECRET))
            return
        self.dice_history.insertItem(0, f'{name} → {total}{special}')
        self.show_roll(None, sides, rolls, total, f'El máster tira {name}: {detail} = {total}{special}')
        if self.combat:
            self.log(f'Tirada {name}: {detail} = {total}{special}')

    # ---------- notas (a lo PrOSperus: .md enlazados con [[…]]) ----------

    def build_notes(self):
        box, lay = panel()
        self.notes_box = box
        top = QHBoxLayout()
        top.addWidget(QLabel('<b>Notas</b>'))
        self.note_pick = QComboBox()
        self.note_pick.currentTextChanged.connect(lambda _: self.show_note())
        top.addWidget(self.note_pick, 1)
        self.note_buttons = {}
        for key, text, checkable in (('new', 'Nueva…', False), ('edit', 'Editar', True), ('map', 'Mapa', True)):
            button = QPushButton(text, checkable=checkable)
            (button.toggled if checkable else button.clicked).connect(
                self.new_note if key == 'new' else lambda _=False: self.show_note())
            self.note_buttons[key] = button
            top.addWidget(button)
        share = QToolButton(text='Mostrar', popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        share.setToolTip('A qué jugadores se enseña esta nota')
        self.note_share_menu = QMenu(share)
        self.note_share_menu.aboutToShow.connect(self.note_menu)
        share.setMenu(self.note_share_menu)
        top.addWidget(share)
        lay.addLayout(top)
        self.note_view = QTextBrowser(openLinks=False)
        self.note_view.anchorClicked.connect(self.follow_link)
        self.note_editor = QPlainTextEdit(placeholderText='Escribe; [[Otra nota]] o [[Corvin Hale]] crea un enlace.')
        self.note_editor.textChanged.connect(self.save_note)
        self.note_map = NoteMap(self.colors, self.traits, self.open_link_name, self.note_moved)
        self.note_pages = QStackedWidget()
        for page in (self.note_view, self.note_editor, self.note_map):
            self.note_pages.addWidget(page)
        lay.addWidget(self.note_pages)
        box.setEnabled(False)  # hasta que haya sesión
        return box

    def notes_dir(self):
        return self.project.path('notas')

    def note_path(self, name):
        return self.notes_dir() / f"{name.replace('/', '-')}.md"

    def refresh_note_list(self, select=None):
        names = sorted(p.stem for p in self.notes_dir().glob('*.md')) if self.notes_dir().is_dir() else []
        select = select or self.note_pick.currentText()
        self.note_pick.blockSignals(True)
        self.note_pick.clear()
        self.note_pick.addItems(names)
        self.note_pick.setCurrentText(select if select in names else (names[0] if names else ''))
        self.note_pick.blockSignals(False)
        self.show_note()

    def show_note(self):
        name = self.note_pick.currentText()
        if self.note_buttons['map'].isChecked():
            self.refresh_note_map()
            self.note_pages.setCurrentWidget(self.note_map)
            return
        text = self.note_path(name).read_text(encoding='utf-8') if name and self.note_path(name).is_file() else ''
        if self.note_buttons['edit'].isChecked() and name:
            self.note_editor.blockSignals(True)  # cargar no es escribir
            self.note_editor.setPlainText(text)
            self.note_editor.blockSignals(False)
            self.note_pages.setCurrentWidget(self.note_editor)
        else:
            self.note_view.setMarkdown(linkify(text) if name else 'Sin notas todavía: pulsa «Nueva…».')
            self.note_pages.setCurrentWidget(self.note_view)

    def save_note(self):
        name = self.note_pick.currentText()
        if self.project and name:
            try:
                write_atomic(self.note_path(name), self.note_editor.toPlainText())
                self.share()  # si algún jugador la ve, le llega
            except OSError as error:
                self.statusBar().showMessage(f'No se pudo guardar la nota: {error}')

    def new_note(self):
        name, ok = QInputDialog.getText(self, 'Nueva nota', 'Título de la nota:')
        if ok and name.strip():
            self.show_view(0)  # se escribe en el panel de notas
            self.open_note(name.strip())
            self.note_buttons['edit'].setChecked(True)

    def open_note(self, name):
        """Abre la nota; si aún no existe la crea (como en PrOSperus: enlazar es crear)."""
        path = self.note_path(name)
        if not path.is_file():
            try:
                self.notes_dir().mkdir(exist_ok=True)
                path.write_text(f'# {name}\n\n', encoding='utf-8')
            except OSError as error:
                self.statusBar().showMessage(f'No se pudo crear la nota: {error}')
                return
        if not self.main_view():  # desde la mesa de personajes o el mapa de notas: encima, sin salir
            self.refresh_note_list(select=self.note_pick.currentText())
            self.refresh_note_map()
            self.show_popup(path)
            return
        self.note_buttons['map'].setChecked(False)
        self.refresh_note_list(select=path.stem)

    def open_link_name(self, name):
        """[[Nombre]]: si es un personaje, su ficha; si no, la nota."""
        rel = f'personajes/{name}.md'
        if self.project and rel in self.project.characters:
            self.open_character(rel)
        else:
            self.open_note(name)

    def note_texts(self):
        return {p.stem: p.read_text(encoding='utf-8') for p in self.notes_dir().glob('*.md')} \
            if self.notes_dir().is_dir() else {}

    def people(self):
        return {Path(rel).stem for rel in self.project.characters}

    def render_sheet(self, view, path):
        """Ficha .md en pergamino, con lo que lleva en sus bolsas al final; una nota, como siempre."""
        text = path.read_text(encoding='utf-8')
        rel = f'personajes/{path.name}'
        if self.project and rel in self.project.characters:
            show_sheet(view, text, path.stem, look(text, self.project.char_state(rel)), self.project.folder, self.traits,
                       inventory(path.stem, text, self.note_texts(), self.people()))
        else:
            plain_view(view, linkify(text))

    def bag_holders(self):
        """{notas/bolsa.md: ficha de quien la lleva}: el jugador de ese personaje ve sus bolsas."""
        found, people = bags(self.note_texts()), self.people()
        return {f"notas/{b.replace('/', '-')}.md": f'personajes/{who}.md'
                for b in found if (who := holder(b, found, people))}

    def refresh_note_map(self):
        if not self.project:
            return
        notes = self.note_texts()
        edges = [(name, target, label) for name, text in notes.items()
                 for target, label in wikilink_labels(text) if target != name]
        nodes = list(dict.fromkeys(list(notes) + [t for _, t, _ in edges]))
        people = self.people()
        texts = {name: excerpt(text) for name, text in notes.items()}
        texts |= {name: self.subtitles.get(f'personajes/{name}.md', '') for name in people}
        found = bags(notes)
        for bag, (where, items) in found.items():  # en el mapa grande: dónde está y qué lleva dentro
            texts[bag] = excerpt(f"En [[{where or '?'}]]: " + ', '.join(items) if items else f"En [[{where or '?'}]], vacía")
        away = {b for b in found if not holder(b, found, people)}
        away |= {t for b in away for item in found[b][1] for t in wikilinks(item)}
        for view in (self.note_map, self.notes_full):
            view.set_graph(nodes, edges, people, self.note_pick.currentText(), self.project.note_pos, texts, found, away)

    def new_bag(self):
        """Nota de bolsa: quién la lleva y «## Dentro» con un objeto por línea."""
        name, ok = QInputDialog.getText(self, 'Nueva bolsa', 'Nombre (Mochila de Brenna, Bolsa de contención…):')
        if not (ok and name.strip()) or not self.project:
            return
        nobody = '(nadie: se queda en un sitio)'
        who, ok = QInputDialog.getItem(self, 'Nueva bolsa', '¿Quién la lleva?', sorted(self.people()) + [nobody], 0, False)
        if not ok:
            return
        path = self.note_path(name.strip())
        if not path.is_file():
            try:
                self.notes_dir().mkdir(exist_ok=True)
                place = '[[Sitio]]' if who == nobody else f'[[{who}]]'
                write_atomic(path, f'# {name.strip()}\n\n- Está en: {place}\n\n## Dentro\n\n- [[Objeto]]\n')
            except OSError as error:
                self.statusBar().showMessage(f'No se pudo crear la bolsa: {error}')
                return
        self.show_view(0)
        self.open_note(name.strip())
        self.note_buttons['edit'].setChecked(True)

    def note_moved(self):
        """Una nota arrastrada en un mapa: se guarda y el otro mapa la pone en el mismo sitio."""
        self.save()
        self.note_map.update()
        self.notes_full.update()

    def build_notes_page(self):
        """Tercera cara de la ventana (F7): el mapa de notas en grande, con un trozo de cada nota."""
        page, lay = panel()
        row = QHBoxLayout()
        for text, slot in (('◀ Volver al mapa (F7)', lambda: self.show_view(0)), ('Nueva nota…', self.new_note),
                           ('Nueva bolsa…', self.new_bag)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addWidget(QLabel('Arrastra las notas para colocarlas; un clic abre la nota. [[Nota|texto]] pone texto en la rama.',
                             objectName='muted'))
        row.addStretch()
        lay.addLayout(row)
        self.notes_full = NoteMap(self.colors, self.traits, self.open_link_name, self.note_moved, detail=True)
        lay.addWidget(self.notes_full, 1)
        self.stack.addWidget(page)

    # ---------- tablas aleatorias (mods) ----------

    def build_tables(self):
        box, lay = panel()
        box.setFixedWidth(280)
        top = QHBoxLayout()
        top.addWidget(QLabel('<b>Tablas</b>'))
        top.addStretch()
        for text, tip, slot in (('↻', 'Recargar mods', self.reload_mods), ('Mods…', 'Abrir la carpeta de mods', self.open_mods)):
            button = QPushButton(text, toolTip=tip, focusPolicy=Qt.FocusPolicy.NoFocus)
            button.clicked.connect(slot)
            top.addWidget(button)
        lay.addLayout(top)
        self.table_list = QListWidget()
        self.table_list.itemClicked.connect(lambda item: self.roll_table(item.text()))
        lay.addWidget(self.table_list, 1)
        self.table_result = QLabel(wordWrap=True, textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.table_result)
        to_note = QPushButton('→ A la nota', focusPolicy=Qt.FocusPolicy.NoFocus)
        to_note.clicked.connect(self.result_to_note)
        lay.addWidget(to_note)
        self.reload_mods()
        return box

    def reload_mods(self):
        self.tables, self.mod_templates, origin = load_mods([BUILTIN_MODS, MODS])
        self.table_list.clear()
        for name in sorted(self.tables):
            item = QListWidgetItem(name)
            item.setToolTip(f'Mod: {origin[name]}')
            self.table_list.addItem(item)

    def open_mods(self):
        try:
            MODS.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.statusBar().showMessage(f'No se pudo crear la carpeta de mods: {error}')
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(MODS)))

    def roll_table(self, name):
        entries = self.tables.get(name)
        if entries:
            self.table_result.setText(expand(random.choice(entries), self.tables))

    def result_to_note(self):
        """Añade el último resultado al final de la nota abierta (o a «Notas de la sesión»)."""
        text = self.table_result.text()
        if not (self.project and text):
            return
        name = self.note_pick.currentText() or 'Notas de la sesión'
        self.open_note(name)
        path = self.note_path(name)
        try:
            write_atomic(path, path.read_text(encoding='utf-8').rstrip('\n') + f'\n- {text}\n')
        except OSError as error:
            self.statusBar().showMessage(f'No se pudo guardar la nota: {error}')
        self.show_note()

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
        dock, w = self.dock('Música', Qt.DockWidgetArea.LeftDockWidgetArea)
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
        self.tabifyDockWidget(self.scenes_dock, dock)  # Escenas o Música, en pestañas
        for d in (self.scenes_dock, dock):
            d.setMinimumWidth(280)  # que no se aplasten al cambiar el tamaño de la ventana
        self.scenes_dock.raise_()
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
        """Personajes en ficha reducida; un clic despliega la ficha entera debajo y otro la pliega."""
        dock, w = self.dock('Personajes', Qt.DockWidgetArea.RightDockWidgetArea)
        lay = QVBoxLayout(w)
        self.chars = QListWidget(objectName='minis')
        self.chars.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chars.itemClicked.connect(self.toggle_sheet)
        self.chars.itemDoubleClicked.connect(
            lambda item: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.char_path(item)))))
        self.shown = None  # la ficha desplegada
        self.sheet_box, box = panel()
        box.setContentsMargins(0, 0, 0, 0)
        self.sheet = QTextBrowser(openLinks=False)
        self.sheet.anchorClicked.connect(self.follow_link)
        self.sheet_edit = QPlainTextEdit(visible=False)
        self.sheet_edit.textChanged.connect(self.save_sheet)
        self.edit_button = QPushButton('Editar', checkable=True, enabled=False)
        self.edit_button.toggled.connect(lambda _: self.show_character(self.shown))
        box.addWidget(self.sheet)
        box.addWidget(self.sheet_edit)
        row = QHBoxLayout()
        row.addWidget(self.edit_button, 1)
        share = QToolButton(text='Jugadores', popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        share.setToolTip('Quién lleva este personaje y quién ve su ficha')
        self.sheet_menu = QMenu(share)
        self.sheet_menu.aboutToShow.connect(self.character_menu)
        share.setMenu(self.sheet_menu)
        row.addWidget(share)
        for text, slot, tip in (('Retrato…', self.set_portrait, 'Imagen del personaje: sale en su ficha y en su tarjeta'),
                                ('Color…', self.set_color, 'Color de su tarjeta, su ficha y sus ramas (por defecto, el de su clase)')):
            button = QPushButton(text, toolTip=tip)
            button.clicked.connect(slot)
            row.addWidget(button)
        box.addLayout(row)
        self.sheet_box.hide()
        lay.addWidget(self.chars, 1)
        lay.addWidget(self.sheet_box, 2)
        row = QHBoxLayout()
        for text, slot in (('Nueva ficha…', self.create_character), ('Importar ficha…', self.import_characters)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        lay.addLayout(row)
        return dock

    def toggle_sheet(self, item):
        if item is self.shown and self.sheet_box.isVisible():
            self.sheet_box.hide()
            self.chars.clearSelection()
        else:
            self.show_character(item)

    def build_board_page(self):
        """Segunda cara de la ventana: reparto | mapa de personajes con iniciativa y turnos | registro del combate."""
        QShortcut(QKeySequence('Esc'), self,
                  activated=lambda: self.table_action.setChecked(False) if self.table_action.isChecked() else self.show_view(0))
        center = QWidget()
        row = QHBoxLayout(center)
        roster, lay = panel()
        self.roster_panel = roster
        roster.setFixedWidth(250)
        self.build_roster(lay)
        board, lay = panel()
        self.build_board(lay)
        self.log_panel, lay = panel()
        self.log_panel.setFixedWidth(270)
        lay.addWidget(QLabel('<b>Combate</b>'))
        self.log_view = QListWidget(wordWrap=True)
        lay.addWidget(self.log_view)
        row.addWidget(roster)
        row.addWidget(board, 1)
        row.addWidget(self.log_panel)
        self.stack.addWidget(center)
        self.saved_docks = []
        self.update_combat_controls()

    def main_view(self):
        return self.stack.currentIndex() == 0

    def show_view(self, index):
        """Forma de la ventana: 0 mapa (escenas, música, fichas), 1 mesa de personajes, 2 mapa de notas.
        Fuera del mapa los paneles laterales se esconden y al volver salen los que estaban."""
        docks = (self.scenes_dock, self.music_dock, self.chars_dock)
        if self.main_view() and index != 0:
            self.saved_docks = [dock for dock in docks if dock.isVisible()]
            for dock in docks:
                dock.hide()
        elif index == 0 and not self.main_view():
            for dock in self.saved_docks:
                dock.show()
        self.stack.setCurrentIndex(index)
        if index == 2:
            self.refresh_note_map()

    def toggle_board(self):
        if self.table_action.isChecked():  # en modo mesa: escena o mesa de personajes, sin salir
            self.stack.setCurrentIndex(3 if self.stack.currentIndex() == 1 else 1)
            return
        self.show_view(0 if self.stack.currentIndex() == 1 else 1)

    # ---------- modo mesa: el proyector apunta a la mesa y es la única pantalla ----------

    def build_table_mode(self):
        self.table_scene = TableScene()
        self.stack.addWidget(self.table_scene)  # cara 3
        self.table_bar = TableBar(self)
        bar = self.table_bar
        bar.add('◀', self.prev_scene, 'Escena anterior')
        bar.add('▶', self.next_scene, 'Escena siguiente')
        self.table_switch = bar.add('Mesa de personajes', self.toggle_board, 'Escena o mesa de personajes (F6)')
        dice = QToolButton(text='Dados', popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(dice)
        for sides in DICE:
            menu.addAction(f'd{sides}', lambda s=sides: (self.announce_roll(None, None, 1, s, 0, f'El máster tira d{s}'),
                                                       bar.wake()))
        dice.setMenu(menu)
        bar.row.addWidget(dice)
        bar.row.addWidget(bar.hint)
        bar.add('Salir del modo mesa', lambda: self.table_action.setChecked(False), 'Esc')
        bar.hide()
        self.table_handle = QToolButton(self, text='☰', toolTip='Controles del modo mesa')
        self.table_handle.setStyleSheet('QToolButton { background: rgba(20, 15, 12, 120); color: rgba(255, 255, 255, 140);'
                                        ' border: none; border-radius: 8px; font-size: 22px; min-width: 44px; min-height: 44px; }')
        self.table_handle.clicked.connect(lambda: bar.wake())
        self.table_handle.hide()
        self.stack.currentChanged.connect(lambda i: self.table_switch.setText('Escena' if i == 1 else 'Mesa de personajes'))

    def set_table_mode(self, on):
        """Modo mesa: la ventana del máster a pantalla completa en el proyector, sin paneles: la escena o la mesa de
        personajes, y una barra que sale y se va. Nada secreto se abre encima (fichas y notas no)."""
        docks = (self.scenes_dock, self.music_dock, self.chars_dock)
        if on:
            if self.project_action.isChecked():
                self.project_action.setChecked(False)  # la ventana del máster ya es lo proyectado
            self.table_saved = (self.stack.currentIndex(), [d for d in docks if d.isVisible()], self.isMaximized())
            for widget in (*docks, self.menuBar(), self.statusBar(), self.roster_panel, self._prosperus_frame):
                widget.hide()
            self.setContentsMargins(0, 0, 0, 0)  # de borde a borde: es lo que cae sobre la mesa
            self.stack.setCurrentIndex(3)
            screen = self.screens.currentText()
            target = next((sc for sc in QGuiApplication.screens() if sc.name() == screen), None) \
                if screen != SHARE_WINDOW else None
            if os.environ.get('SWAYSOCK'):
                self.showFullScreen()
                if target:
                    sway(f'[pid={os.getpid()} title="Mesa de juego$"] move container to output "{target.name()}", fullscreen enable')
            else:
                if target:
                    self.setScreen(target)
                    self.setGeometry(target.geometry())
                self.showFullScreen()
            self.table_handle.move(10, 10)
            self.table_handle.show()
            self.table_handle.raise_()
            self.table_bar.wake('Arriba o ☰: estos botones.')
            QApplication.instance().installEventFilter(self)
            return
        QApplication.instance().removeEventFilter(self)
        self.table_bar.hide()
        self.table_handle.hide()
        index, shown, maximized = getattr(self, 'table_saved', (0, list(docks), True))
        for widget in (self.menuBar(), self.statusBar(), self.roster_panel, self._prosperus_frame):
            widget.show()
        self.setContentsMargins(24, 22, 24, 24)
        self.showNormal()
        if maximized:
            self.showMaximized()
        self.stack.setCurrentIndex(index if index != 3 else 0)
        for dock in shown if self.main_view() else []:
            dock.show()
        if not self.main_view():
            self.saved_docks = shown

    def eventFilter(self, obj, event):
        """En modo mesa, acercarse al borde de arriba saca la barra."""
        if event.type() in (QEvent.Type.MouseMove, QEvent.Type.TouchBegin) and self.table_action.isChecked():
            pos = self.mapFromGlobal(QCursor.pos())
            if 0 <= pos.y() < 70 and self.rect().contains(pos) and not self.table_bar.isVisible():
                self.table_bar.wake()
        return False


    def toggle_notes(self):
        if self.table_action.isChecked():  # las notas son del máster: en modo mesa se verían proyectadas
            self.table_bar.wake('El mapa de notas no se abre en modo mesa: se vería proyectado.')
            return
        self.show_view(0 if self.stack.currentIndex() == 2 else 2)

    def build_board(self, lay):
        self.board = Board(self.colors, self.traits)
        self.board.on_attack = self.attack
        self.combat, self.combat_log, self.combat_file = None, [], None
        self.initiative = QPushButton('Iniciativa', checkable=True)
        self.initiative.setToolTip('Muestra un escudo en cada tarjeta para apuntar la iniciativa')
        self.initiative.toggled.connect(self.board.set_initiative)
        self.initiative.toggled.connect(lambda _: self.update_combat_controls())
        self.initiative.toggled.connect(lambda _: self.share())
        self.simultaneous = QPushButton('Simultáneo', checkable=True)
        self.simultaneous.setToolTip('Turnos simultáneos: cada uno prepara su acción y se resuelven todas a la vez')
        self.simultaneous.toggled.connect(lambda _: self.update_combat_controls())
        self.turn_label = QLabel(wordWrap=True)  # en su propia línea: el orden de la ronda puede ser largo
        self.attack_tool = QPushButton('⚔ Atacar', checkable=True)
        self.attack_tool.setToolTip('Arrastra desde cualquier punto hasta la tarjeta del objetivo')
        self.attack_tool.toggled.connect(self.board.set_attacking)
        row = QHBoxLayout()
        back = QPushButton('◀ Volver al mapa (F6)')
        back.clicked.connect(self.toggle_board)
        row.addWidget(back)
        row.addWidget(self.initiative)
        row.addWidget(self.simultaneous)
        self.combat_buttons = {}
        for key, text, slot in (('start', 'Iniciar combate', self.start_combat),
                                ('prepare', 'Preparar acción…', self.prepare_dialog), ('defend', 'Defender', self.defend),
                                ('describe', '✎ Describir acción', self.describe), ('next', 'Siguiente turno ▶', self.next_turn),
                                ('end', 'Terminar combate', self.end_combat)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            self.combat_buttons[key] = button
        row.addWidget(self.combat_buttons['start'])
        row.addWidget(self.attack_tool)
        for key in ('prepare', 'defend', 'describe', 'next', 'end'):
            row.addWidget(self.combat_buttons[key])
        row.addStretch()
        lay.addLayout(row)
        lay.addWidget(self.turn_label)
        scroll = QScrollArea(widgetResizable=True, frameShape=QScrollArea.Shape.NoFrame)
        scroll.setWidget(self.board)
        scroll.viewport().setAutoFillBackground(False)
        lay.addWidget(scroll, 1)

    def build_roster(self, lay):
        """Todos los personajes como tarjetas; la casilla decide quién entra en la mesa de personajes."""
        lay.addWidget(QLabel('<b>Reparto</b>'))
        self.roster = QListWidget(objectName='roster', wordWrap=True)
        self.roster.setTextElideMode(Qt.TextElideMode.ElideNone)  # líneas enteras, aunque ocupen dos
        self.roster.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.roster.itemChanged.connect(self.mark_character)
        self.roster.itemClicked.connect(lambda item: self.open_character(item.data(Qt.ItemDataRole.UserRole)))
        lay.addWidget(self.roster)
        lay.addWidget(QLabel('Marca quién está en la mesa.', objectName='muted'))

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
        action(files, 'Nueva ficha de personaje…', self.create_character)
        action(files, 'Importar ficha de personaje…', self.import_characters)
        files.addSeparator()
        action(files, 'Abrir carpeta de mods…', self.open_mods)
        action(files, 'Recargar mods', self.reload_mods)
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
        action(view, 'Mesa de personajes', self.toggle_board, 'F6')
        action(view, 'Mapa de notas', self.toggle_notes, 'F7')
        self.table_action = action(view, 'Modo mesa (el proyector sobre la mesa, sin segunda pantalla)', self.set_table_mode,
                                   'F8', checkable=True)
        self.board_button.clicked.connect(self.toggle_board)
        self.notes_button.clicked.connect(self.toggle_notes)
        view.addSeparator()
        for dock in (self.scenes_dock, self.music_dock, self.chars_dock):
            view.addAction(dock.toggleViewAction())
        game = bar.addMenu('&Partida')
        self.serve_action = action(game, 'Abrir a jugadores…', self.set_serving, checkable=True)
        action(game, 'Jugadores…', self.edit_players)
        action(game, 'Contraseña de máster…', self.set_master_password)
        game.addSeparator()
        action(game, 'Unirse a una mesa (jugador)…', self.join)
        about = bar.addMenu('A&yuda')
        action(about, 'Cómo jugar a distancia (Tailscale)', lambda: QDesktopServices.openUrl(QUrl(TAILSCALE_GUIDE)))
        if DONATE:
            action(about, '♥ Apoyar el proyecto', lambda: QDesktopServices.openUrl(QUrl(DONATE)))
        action(about, 'Acerca de Mesa de juego', self.about)

    def about(self):
        QMessageBox.about(self, 'Acerca de Mesa de juego', ABOUT + (
            f'<br><br>Si te gusta, puedes <a href="{DONATE}">apoyar el proyecto</a>. ♥' if DONATE else ''))

    # ---------- jugadores en red ----------

    def set_serving(self, on):
        if not on:
            if self.server:
                self.server.cerrar()
            self.server = None
            self.statusBar().showMessage('Partida cerrada a los jugadores.')
            return
        if self.project and not self.project.players:
            self.edit_players()
        server = Servidor(self.players_changed, self.player_request) if self.project and self.project.players else None
        if server:
            server.al_recordar = self.save
        if not server or not server.escuchar():
            self.serve_action.blockSignals(True)
            self.serve_action.setChecked(False)
            self.serve_action.blockSignals(False)
            if server:
                QMessageBox.warning(self, 'Abrir a jugadores', f'No se pudo abrir el puerto {PUERTO}: '
                                    f'{server.tcp.errorString()}')
            return
        self.server = server
        self.publish()
        self.edit_players()  # el código, a mano para pasárselo

    def players_changed(self, text):
        names = self.server.nombres() if self.server else []
        self.statusBar().showMessage(f"{text} · Jugadores: {', '.join(names) or 'ninguno'}")

    def share(self):
        if self.server:
            self.share_timer.start()

    def publish(self):
        if self.server and self.project:
            scene = self.scene()
            args = (self.project, '' if scene is self.default_scene else scene['image'],
                    self.combat.current() if self.combat else None, self.initiative.isChecked())
            extra = ([(a, t, self.board.arrow_labels.get((a, t), '')) for a, t in self.board.arrows],
                     sorted(self.board.ready), isinstance(self.combat, Volley), list(self.board.links), self.bag_holders(),
                     dict(self.board.looks))
            self.server.publicar(self.project.folder, lambda user: vista(*args, user, *extra), self.project.players,
                                 self.project.ident, self.project.keys)

    def player_request(self, user, message):
        """Lo que pide un jugador: tirar dados o atacar (tira el máster, todos lo ven; el ataque lo acepta el máster),
        gastar o recuperar un recurso de su personaje, o descansar (el máster decide)."""
        rel = next((r for r in self.project.characters if self.project.char_state(r)['jugador'] == user), None)
        who = f'{user} ({self.name(rel)})' if rel else user
        kind = message.get('tipo')
        if kind == 'tirada':
            dice = parse_dice(str(message.get('dados', '')))
            if dice:
                self.announce_roll(user, rel, *dice, f"{who} tira {message['dados']}")
            return
        if kind == 'ataque':
            self.player_attack(user, rel, who, message)
            return
        if kind == 'piel':  # la piel de sus dados: la ven todos
            skin = skin_ok(message.get('piel'))
            if rel and skin:
                self.project.char_state(rel)['dado'] = skin
                self.board.looks.setdefault(rel, {})['dado'] = skin
                self.save()
                self.share()
            return
        if kind == 'listo':
            text = ' '.join(str(message.get('texto', '')).split())[:200]
            if rel in self.board.cards and isinstance(self.combat, Volley) and text:
                self.prepare(rel, {'texto': text, 'usuario': user})
                self.tell(user, 'Acción preparada: espera a que estén todos.')
            return
        try:
            text = self.project.path(rel).read_text(encoding='utf-8')
        except (TypeError, OSError, UnicodeDecodeError):  # sin personaje, o ficha que no es texto
            return
        state = self.project.char_state(rel)
        sync_resources(state, text)
        if kind == 'recurso':
            value, name = message.get('valor'), message.get('nombre')
            if name not in state['recursos'] or not isinstance(value, int) or not 0 <= value <= state['recursos'][name][1]:
                return
            state['recursos'][name][0] = value
            self.resources_changed(rel)
        elif message.get('cual') in ('corto', 'largo'):
            rest_kind = message['cual']

            def accept():
                rest(state, self.project.path(rel).read_text(encoding='utf-8'), rest_kind)
                self.tell(user, f'Descanso {rest_kind} hecho.')
                self.resources_changed(rel)

            self.ask_master(f'{who} quiere hacer un descanso {rest_kind}.', accept,
                            lambda: self.tell(user, f'El máster no permite el descanso {rest_kind}.'))

    def prepare(self, rel, action):
        """Combate simultáneo: guarda la acción (secreta hasta resolver); con todos listos, se resuelve sola."""
        if self.combat.prepare(rel, action):
            self.board.arrows.clear()  # lo dibujado dura una ronda
            self.board.notes.clear()
            self.log(f'— Ronda {self.combat.round}: preparad vuestras acciones —')
        self.log(f'{self.name(rel)} tiene su acción preparada')
        self.show_turn(announce=False)
        if self.combat.complete():
            QTimer.singleShot(700, self.resolve)  # un momento para que se vea el último «Listo»

    def resolve(self):
        """¡Todos a la vez! Cada ataque se tira a la vez (los dados botan juntos) y el máster acepta o rechaza cada uno."""
        if not isinstance(self.combat, Volley):
            return
        actions = self.combat.take()
        if not actions:
            return
        self.log(f'¡Todos a la vez! Se resuelve la ronda {self.combat.round}')
        for rel, action in actions:
            if action.get('objetivo') in self.board.cards:
                self.resolve_attack(rel, action)
            else:
                self.board.notes[rel] = action['texto']
                self.log(f"{self.name(rel)}: {action['texto']}")
        self.show_turn(announce=False)
        self.board.redraw()

    def prepare_dialog(self):
        """El máster prepara la acción de alguien (sus PNJ, o la de un jugador que no tiene la app)."""
        rels = list(self.board.cards)
        dialog = QDialog(self, windowTitle='Preparar acción')
        form = QFormLayout(dialog)
        actor, target = QComboBox(), QComboBox()
        for rel in rels:
            actor.addItem(self.name(rel), rel)
            target.addItem(self.name(rel), rel)
        target.insertItem(0, 'Otra acción (descríbela)', None)
        target.setCurrentIndex(0)
        bonus = QSpinBox(minimum=-20, maximum=30, prefix='+ ')
        damage = QLineEdit(placeholderText='1d8+3')
        text = QLineEdit(placeholderText='Se esconde tras la columna…')
        for label, widget in (('Quién:', actor), ('Objetivo:', target), ('Para golpear:', bonus), ('Daño:', damage),
                              ('Acción:', text)):
            form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted or not isinstance(self.combat, Volley):
            return
        rel, aim = actor.currentData(), target.currentData()
        if aim and aim != rel:
            self.prepare(rel, {'objetivo': aim, 'bonificador': bonus.value(), 'daño': damage.text().strip(),
                               'usuario': '', 'arma': ''})
        elif text.text().strip():
            self.prepare(rel, {'texto': ' '.join(text.text().split()), 'usuario': ''})

    def resources_changed(self, rel):
        if rel in self.board.cards:
            self.board.cards[rel].refresh()
        self.card_changed()

    def tell(self, user, text):
        if self.server:
            self.server.avisa(user, text)

    def ask_master(self, text, on_yes, on_no):
        """Pregunta al máster sin parar la mesa: varias peticiones pueden esperar a la vez."""
        box = QMessageBox(QMessageBox.Icon.Question, 'Petición de un jugador', text,
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        box.button(QMessageBox.StandardButton.Yes).setText('Aceptar')
        box.button(QMessageBox.StandardButton.No).setText('Rechazar')
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setModal(False)
        box.finished.connect(lambda _: (on_yes if box.clickedButton() is box.button(QMessageBox.StandardButton.Yes)
                                        else on_no)())
        box.show()

    def announce_roll(self, user, rel, count, sides, mod, why):
        """Tira el máster (nadie puede trucarla) y todos ven el dado botando desde la tarjeta de quien tira."""
        rolls, total = roll(count, sides, mod)
        special = ' · ¡crítico!' if (count, sides, rolls[0]) == (1, 20, 20) else \
            ' · pifia' if (count, sides, rolls[0]) == (1, 20, 1) else ''
        text = f"{why}: {' + '.join(map(str, rolls))}{f' {mod:+d}' if mod else ''} = {total}{special}"
        self.show_roll(rel, sides, rolls, total, text)
        self.dice_history.insertItem(0, text)
        self.log(text)
        return rolls, total

    def show_roll(self, rel, sides, rolls, total, text):
        """Los dados a la vista de todos: en la mesa, en la escena, en el proyector y en las apps de los jugadores."""
        skin = self.board.looks.get(rel, {}).get('dado') if rel else self.skins.get(self.dice_skin.currentText())
        self.board.effects.throw(rel, sides, rolls, str(total), skin)
        for stage in (self.preview, self.projector, self.table_scene):
            stage.throw(sides, rolls, str(total), self.board.colors, skin)
        if self.server:
            self.server.difunde({'tipo': 'dado', 'quien': rel, 'caras': sides, 'tiradas': rolls, 'total': total,
                                 'texto': text, 'piel': skin})

    def player_attack(self, user, rel, who, message):
        target, bonus, damage = message.get('objetivo'), message.get('bonificador'), message.get('daño', '')
        if not rel or target not in self.board.cards or target == rel or not isinstance(bonus, int) \
                or not -20 <= bonus <= 30:
            self.tell(user, 'Ese ataque no se puede: el objetivo tiene que estar en la mesa.')
            return
        action = {'objetivo': target, 'bonificador': bonus, 'daño': str(damage)[:20], 'usuario': user,
                  'arma': ' '.join(str(message.get('arma', '')).split())[:40],
                  'tipo': ' '.join(str(message.get('tipo_daño', '')).split())[:30]}
        if isinstance(self.combat, Volley):  # se guarda en secreto hasta que estén todos
            if rel in self.board.cards:
                self.prepare(rel, action)
                self.tell(user, f'Ataque a {self.name(target)} preparado: espera a que estén todos.')
            return
        self.resolve_attack(rel, action)

    def resolve_attack(self, rel, action):
        """Tira el ataque (todos ven el dado) y el máster decide si golpea; si sí, se aplica el daño tirado."""
        user, target, damage, weapon = action['usuario'], action['objetivo'], action['daño'], action['arma']
        kind = action.get('tipo', '')
        who = f'{user} ({self.name(rel)})' if user else self.name(rel)
        rolls, total = self.announce_roll(user, rel, 1, 20, action['bonificador'], f"{who} ataca a {self.name(target)}"
                                          + (f' con {weapon}' if weapon else '')
                                          + (f" ({damage}{' ' + kind if kind else ''})" if damage else ''))
        dice = parse_dice(str(damage))
        hurt = roll(*dice)[1] if dice else 0
        hurt = hurt * 2 if rolls[0] == 20 else hurt  # shortcut: el crítico dobla el total, no solo los dados
        hurt_text = f" · daño {hurt}{' ' + kind if kind else ''} ({damage})" if dice else ''

        def accept():
            if target in self.board.cards:
                self.attack(target, rel, max(hurt, 0), weapon, kind)
                self.tell(user, f'El máster acepta tu ataque a {self.name(target)}.')

        def reject():
            self.log(f'{self.name(rel)} no golpea a {self.name(target)}')
            self.tell(user, f'Tu ataque a {self.name(target)} no golpea.')

        self.ask_master(f'{who} ataca a {self.name(target)}: {total} para golpear{hurt_text}.\n¿Golpea?',
                        accept, reject)

    def visibility_menu(self, menu, who, on_change, owner=None):
        """Menú «quién ve esto»: Todos o jugadores sueltos; con owner, también quién lleva el personaje."""
        menu.clear()
        players = sorted(self.project.players) if self.project else []
        if not players:
            menu.addAction('Sin jugadores: Partida → Jugadores…').setEnabled(False)
            return
        if owner is not None:
            menu.addSection('Lo lleva')
            for name in ['', *players]:
                a = menu.addAction(name or 'Nadie (lo lleva el máster)', lambda n=name: on_change(owner=n))
                a.setCheckable(True)
                a.setChecked(owner == name)
            menu.addSection('Ven la ficha entera')
        for name in ['*', *players]:
            a = menu.addAction('Todos' if name == '*' else name,
                               lambda n=name: on_change(who=[x for x in who if x != n] if n in who else who + [n]))
            a.setCheckable(True)
            a.setChecked(name in who)

    def character_menu(self):
        rel = self.shown.data(Qt.ItemDataRole.UserRole) if self.shown and self.project else None
        if not rel:
            self.sheet_menu.clear()
            return
        state = self.project.char_state(rel)

        def change(who=None, owner=None):
            if owner is not None:
                state['jugador'] = owner
            if who is not None:
                state['ven'] = who
            self.save()

        self.visibility_menu(self.sheet_menu, state['ven'], change, owner=state['jugador'])
        # Ramas de esta ficha: las ve quien ve la ficha; aquí se enseña una suelta a quien se quiera.
        mine = [(dst, label) for src, dst, label in self.board.links if src == rel]
        if mine and self.project.players:
            self.sheet_menu.addSection('Ramas que ven aparte (sin ver la ficha)')
            for dst, label in mine:
                key = f'{rel}>{dst}'

                def change_link(who=None, owner=None, key=key):
                    if who:
                        self.project.link_view[key] = who
                    else:
                        self.project.link_view.pop(key, None)
                    self.save()

                sub = self.sheet_menu.addMenu(f'{label} {self.name(dst)}'.strip())
                self.visibility_menu(sub, self.project.link_view.get(key, []), change_link)

    def note_menu(self):
        name = self.note_pick.currentText()
        if not name or not self.project:
            self.note_share_menu.clear()
            return

        def change(who=None, owner=None):
            if who:
                self.project.note_view[name] = who
            else:
                self.project.note_view.pop(name, None)
            self.save()

        self.visibility_menu(self.note_share_menu, self.project.note_view.get(name, []), change)

    def ask_password(self, title, text):
        password, ok = QInputDialog.getText(self, title, text, QLineEdit.EchoMode.Password)
        return password if ok else None

    def table_code(self, address=None):
        """Dirección para el código (la elegida, o la de Tailscale si la hay) y el código de la mesa."""
        addresses = direcciones() or ['127.0.0.1']
        address = address if address in addresses else self.code_address if self.code_address in addresses \
            else next((a for a in addresses if a.startswith('100.')), addresses[0])
        return address, codigo(address, PUERTO, self.project.ident)

    def edit_players(self):
        """Jugadores de la mesa: el código para entrar y, por jugador, su nombre, el personaje que lleva, su contraseña."""
        if not self.project:
            return
        self.save()  # el identificador de la mesa (va en el código) queda guardado
        dialog = QDialog(self, windowTitle='Jugadores de la mesa')
        dialog.setMinimumWidth(680)
        lay = QVBoxLayout(dialog)
        top = QHBoxLayout()
        code = QLabel(textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse,
                      alignment=Qt.AlignmentFlag.AlignCenter)
        where = QComboBox(toolTip='Dirección que va en el código: la de Tailscale (100.…) para jugar a distancia')
        where.addItems(direcciones() or ['127.0.0.1'])
        where.setCurrentText(self.table_code()[0])
        copy = QPushButton('Copiar')
        top.addWidget(QLabel('<b>Código de la mesa</b>'), 1)
        top.addWidget(where)
        top.addWidget(copy)
        lay.addLayout(top)
        lay.addWidget(code)
        open_note = QLabel(wordWrap=True, objectName='muted')
        lay.addWidget(open_note)

        def show_code():
            self.code_address, text = self.table_code(where.currentText())
            code.setText(f'<b style="font-size: 24px; letter-spacing: 2px">{text}</b>')
            open_note.setText('Pásalo a tus jugadores: entran con «Unirse a una mesa», el código, su nombre y su contraseña. '
                              + ('La mesa está abierta.' if self.server else
                                 'Aún está cerrada: Partida → Abrir a jugadores cuando empecéis.'))
        where.currentTextChanged.connect(lambda _: show_code())
        copy.clicked.connect(lambda: (QGuiApplication.clipboard().setText(self.table_code(where.currentText())[1]),
                                      copy.setText('¡Copiado!')))
        show_code()
        holder = QVBoxLayout()
        lay.addLayout(holder)
        names = {Path(rel).stem: rel for rel in self.project.characters}

        def changed():
            self.save()
            self.share()
            rebuild()

        def assign(name, choice):
            for rel in self.project.characters:
                state = self.project.char_state(rel)
                if state['jugador'] == name and rel != names.get(choice):
                    state['jugador'] = ''
            if choice in names:
                self.project.char_state(names[choice])['jugador'] = name
            changed()

        def new_password(name):
            password = self.ask_password('Contraseña', f'Contraseña nueva de {name}:')
            if password:
                self.project.players[name] = cifra(password)
                self.project.keys.pop(name, None)  # los ordenadores recordados tienen que volver a entrar
                if self.server:
                    self.server.echa(name, 'El máster te ha cambiado la contraseña: vuelve a entrar con la nueva.')
                changed()

        def remove(name):
            if QMessageBox.question(dialog, 'Quitar jugador', f'¿Quitar a {name} de esta mesa?') \
                    != QMessageBox.StandardButton.Yes:
                return
            self.project.players.pop(name, None)
            self.project.keys.pop(name, None)
            for rel in self.project.characters:
                if self.project.char_state(rel)['jugador'] == name:
                    self.project.char_state(rel)['jugador'] = ''
            if self.server:
                self.server.echa(name, 'Ya no tienes cuenta en esta mesa.')
            changed()

        def add():
            name, ok = QInputDialog.getText(dialog, 'Nuevo jugador', 'Su nombre en esta mesa:')
            name = ' '.join(name.split())[:40]
            if not (ok and name):
                return
            if name in self.project.players:
                QMessageBox.warning(dialog, 'Nuevo jugador', f'Ya hay un jugador llamado {name}.')
                return
            password = self.ask_password('Nuevo jugador', f'Contraseña de {name}:')
            if password:
                self.project.players[name] = cifra(password)
                changed()

        def rebuild():
            while holder.count():
                holder.takeAt(0).widget().deleteLater()
            table = QWidget()
            grid = QGridLayout(table)
            inside = self.server.nombres() if self.server else []
            for col, title in enumerate(('Nombre', 'Personaje', '', '')):
                grid.addWidget(QLabel(f'<b>{title}</b>'), 0, col)
            for row, name in enumerate(sorted(self.project.players), 1):
                grid.addWidget(QLabel(name + (' <span style="color: #6cc08a">● dentro</span>' if name in inside else '')), row, 0)
                pick = QComboBox()
                pick.addItems(['—'] + sorted(names))
                pick.setCurrentText(next((Path(rel).stem for rel in self.project.characters
                                          if self.project.char_state(rel)['jugador'] == name), '—'))
                pick.currentTextChanged.connect(lambda choice, n=name: assign(n, choice))
                grid.addWidget(pick, row, 1)
                for col, (text, slot) in enumerate((('Contraseña…', new_password), ('Quitar', remove)), 2):
                    button = QPushButton(text)
                    button.clicked.connect(lambda _=False, n=name, f=slot: f(n))
                    grid.addWidget(button, row, col)
            if not self.project.players:
                grid.addWidget(QLabel('Aún no hay jugadores: pulsa «Nuevo jugador…».', objectName='muted'), 1, 0, 1, 4)
            holder.addWidget(table)

        rebuild()
        bottom = QHBoxLayout()
        new = QPushButton('Nuevo jugador…')
        new.clicked.connect(add)
        close = QPushButton('Cerrar')
        close.clicked.connect(dialog.accept)
        bottom.addWidget(new)
        bottom.addStretch()
        bottom.addWidget(close)
        lay.addLayout(bottom)
        dialog.exec()

    def set_master_password(self):
        if not self.project:
            return
        password = self.ask_password('Contraseña de máster', 'Contraseña para abrir esta partida como máster '
                                     '(vacía = sin contraseña):')
        if password is not None:
            self.project.master_key = cifra(password) if password else ''
            self.save()
            self.statusBar().showMessage('Contraseña de máster ' + ('puesta.' if password else 'quitada.'))

    def unlock(self, project):
        """Abrir como máster pide su contraseña, si la partida tiene."""
        while project.master_key:
            password = self.ask_password('Contraseña de máster', f'Contraseña de máster de «{project.folder.stem}»:')
            if password is None:
                return False
            if comprueba(password, project.master_key):
                return True
        return True

    def join(self):
        from jugador import Jugador  # aquí: jugador importa de mesa
        self.player = self.player or Jugador(self.theme)
        self.player.show()
        self.player.conectar()

    # ---------- fondo con el estilo de PrOSperus ----------

    def paintEvent(self, event):
        paint_backdrop(self)

    # ---------- proyector ----------

    def fill_screens(self, *_):
        self.screens.clear()
        for screen in QGuiApplication.screens():
            g = screen.geometry()
            self.screens.addItem(f'{screen.name()} · {g.width()}×{g.height()}')
        self.screens.setCurrentIndex(self.screens.count() - 1)  # el último conectado suele ser el proyector
        self.screens.addItem(SHARE_WINDOW)

    def set_projecting(self, on):
        self.project_button.setText('Quitar proyección (F5)' if on else 'Proyectar (F5)')
        if not on:
            self.projector.hide()
            return
        if self.screens.currentText() == SHARE_WINDOW:
            # Ventana normal (16:9) en vez de pantalla completa: Discord, Meet, OBS… la eligen por su título.
            self.projector.unsetCursor()
            self.projector.showNormal()
            self.projector.resize(1280, 720)
            return
        self.projector.setCursor(Qt.CursorShape.BlankCursor)
        screen = QGuiApplication.screens()[max(self.screens.currentIndex(), 0)]
        self.projector.setScreen(screen)
        if not os.environ.get('SWAYSOCK'):
            self.projector.setGeometry(screen.geometry())  # Windows/X11: a pantalla completa en esa salida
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
        self.table_scene.show_image(path)
        self.share()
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
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, rel)
        self.chars.addItem(item)
        self.chars.setItemWidget(item, MiniCard())
        card = QListWidgetItem()
        card.setData(Qt.ItemDataRole.UserRole, rel)
        card.setFlags(card.flags() | Qt.ItemFlag.ItemIsUserCheckable)  # marcada: sale en la mesa de personajes
        card.setCheckState(Qt.CheckState.Checked if self.project.char_state(rel)['mesa'] else Qt.CheckState.Unchecked)
        self.roster.addItem(card)
        self.refresh_roster()

    def refresh_roster(self):
        """Texto de cada tarjeta del reparto: nombre, subtítulo de la ficha y vida."""
        self.roster.blockSignals(True)  # cambiar el texto no es marcar
        for i in range(self.roster.count()):
            item = self.roster.item(i)
            rel = item.data(Qt.ItemDataRole.UserRole)
            s = self.project.char_state(rel)
            lines = [Path(rel).stem, self.subtitles.get(rel, ''),
                     f"PG {s['pg']}/{s['pg_max']}" + (' · ' + ', '.join(s['estados']) if s['estados'] else '')]
            item.setText('\n'.join(line for line in lines if line))
        self.roster.blockSignals(False)
        for i in range(self.chars.count()):  # y las fichas reducidas de la ventana principal
            item = self.chars.item(i)
            rel = item.data(Qt.ItemDataRole.UserRole)
            card = self.chars.itemWidget(item)
            card.show_state(Path(rel).stem, self.subtitles.get(rel, ''), self.armors.get(rel, ''),
                            self.project.char_state(rel))
            item.setSizeHint(card.sizeHint() + QSize(0, 8))  # + el margen del recuadro

    def card_changed(self):
        self.save()
        self.refresh_roster()
        self.update_combat_controls()

    # ---------- combate ----------

    def initiatives(self):
        """Iniciativa escrita en el escudo de cada tarjeta de la mesa; None si falta alguna."""
        try:
            return {rel: int(card.shield.text()) for rel, card in self.board.cards.items()}
        except ValueError:
            return None

    def update_combat_controls(self):
        volley = self.simultaneous.isChecked()
        ready = bool(self.board.cards) and (volley or self.initiative.isChecked() and self.initiatives() is not None)
        if self.combat and not self.board.cards:
            self.end_combat()
        elif isinstance(self.combat, Volley):
            self.combat.sync(list(self.board.cards))  # alguien entró o salió de la mesa
            self.show_turn(announce=False)
        elif self.combat and ready:
            self.combat.sync(self.initiatives())  # alguien entró, salió o cambió su iniciativa
            self.show_turn(announce=False)
        in_volley = isinstance(self.combat, Volley)
        self.combat_buttons['start'].setVisible(ready and not self.combat)
        for key in ('next', 'end'):
            self.combat_buttons[key].setVisible(bool(self.combat))
        for key in ('defend', 'describe'):
            self.combat_buttons[key].setVisible(bool(self.combat) and not in_volley)
        self.combat_buttons['prepare'].setVisible(in_volley)
        self.combat_buttons['next'].setText('Resolver ahora ▶' if in_volley else 'Siguiente turno ▶')
        self.attack_tool.setVisible(bool(self.combat) and not in_volley)
        self.initiative.setEnabled(not self.combat)  # los escudos no se esconden en mitad del combate
        self.simultaneous.setEnabled(not self.combat)
        self.turn_label.setVisible(bool(self.combat))
        self.log_panel.setVisible(bool(self.combat) or self.log_view.count() > 0)

    def name(self, rel):
        return Path(rel).stem

    def log(self, text):
        """Al panel y al archivo del combate, que se reescribe entero en cada línea (es corto)."""
        line = f'R{self.combat.round} · {text}' if self.combat else text  # fuera de combate: solo al panel
        self.log_view.addItem(line)
        self.log_view.scrollToBottom()
        self.log_panel.setVisible(True)
        if not self.combat:
            return
        self.combat_log.append(line)
        try:
            self.combat_file.parent.mkdir(exist_ok=True)
            write_atomic(self.combat_file, f'# {self.combat_file.stem}\n\n' + '\n'.join(f'- {x}' for x in self.combat_log) + '\n')
        except OSError as error:
            self.statusBar().showMessage(f'No se pudo guardar el registro: {error}')

    def start_combat(self):
        volley = self.simultaneous.isChecked()
        self.combat, self.combat_log = (Volley(list(self.board.cards)) if volley else Combat(self.initiatives())), []
        self.combat_file = self.project.path(f"combates/Combate {datetime.now():%Y-%m-%d %H.%M}.md")
        self.log_view.clear()
        self.board.arrows.clear()
        self.board.defending.clear()
        self.board.notes.clear()
        self.board.ready.clear()
        if volley:
            self.log('Empieza el combate con turnos simultáneos: cada uno prepara su acción y se resuelven a la vez.')
        else:
            self.log('Empieza el combate. Orden por iniciativa: ' + ', '.join(
                f'{self.name(r)} ({v})' for r, v in sorted(self.combat.initiatives.items(), key=lambda x: -x[1])))
        self.update_combat_controls()
        self.show_turn()

    def show_turn(self, announce=True):
        if isinstance(self.combat, Volley):
            self.board.ready = set(self.combat.actions)
            self.board.set_current(None)
            names = ', '.join(('✔ ' if r in self.board.ready else '… ') + self.name(r) for r in self.combat.order())
            self.turn_label.setText(f'Ronda {self.combat.round} · preparados {len(self.board.ready)} de '
                                    f'{len(self.combat.order())}: {names}')
            self.share()
            return
        current = self.combat.current()
        if announce:
            self.board.defending.discard(current)  # defenderse dura hasta su siguiente turno
            self.board.notes.pop(current, None)
            state = self.project.char_state(current)
            self.log(f'Turno de {self.name(current)}' + (' (caído)' if state['pg'] == 0 and state['pg_max'] else ''))
        self.board.set_current(current)
        order = ' → '.join(f'<b>{self.name(r)}</b>' if r == current else self.name(r) for r in self.combat.order())
        self.turn_label.setText(f'Ronda {self.combat.round}: {order}')
        self.share()

    def next_turn(self):
        if isinstance(self.combat, Volley):
            self.resolve()
            return
        self.attack_tool.setChecked(False)
        if self.combat.advance():
            self.board.arrows.clear()  # lo dibujado dura una ronda
            self.board.notes.clear()
            self.log(f'— Ronda {self.combat.round}: ' + ' → '.join(self.name(r) for r in self.combat.order()) + ' —')
        self.show_turn()

    def attack(self, target, attacker=None, damage=0, weapon='', kind=''):
        """Ataque del que tiene el turno (herramienta ⚔) o de un jugador que el máster aceptó (con su daño tirado).
        Arma, daño y tipo salen en la flecha y en un aviso a todos los jugadores."""
        attacker = attacker or self.combat.current()
        self.attack_tool.setChecked(False)
        damage, ok = QInputDialog.getInt(self, 'Ataque', f'Daño de {self.name(attacker)} a {self.name(target)} '
                                         '(0 = falla):', damage, 0, 999)
        if not ok:
            return
        self.board.arrows.append((attacker, target))
        self.board.grow_arrow(attacker, target)
        hit = f"{damage} {kind or 'de daño'}" if damage else 'falla'
        self.board.arrow_labels[(attacker, target)] = f'{weapon} · {hit}' if weapon else hit
        if self.server:
            self.server.difunde({'tipo': 'aviso', 'texto': f"{self.name(attacker)} {'golpea' if damage else 'falla'} a "
                                 f"{self.name(target)}" + (f' con {weapon}' if weapon else '')
                                 + (f": {damage} de daño{' ' + kind if kind else ''}" if damage else '')})
        state = self.project.char_state(target)
        apply_hp(state, -damage)
        self.board.cards[target].refresh()
        guard = ' (se estaba defendiendo)' if target in self.board.defending else ''
        result = f"{damage} de daño, le quedan {state['pg']}/{state['pg_max']}" if damage else 'falla'
        self.log(f'{self.name(attacker)} ataca a {self.name(target)}{guard}: {result}'
                 + (f' · ¡{self.name(target)} cae!' if damage and state['pg'] == 0 else ''))
        self.card_changed()
        self.board.redraw()

    def defend(self):
        current = self.combat.current()
        self.board.defending.add(current)
        self.log(f'{self.name(current)} se defiende')
        self.board.redraw()

    def describe(self):
        current = self.combat.current()
        text, ok = QInputDialog.getMultiLineText(self, 'Describir acción', f'¿Qué hace {self.name(current)}?')
        text = ' '.join(text.split())
        if ok and text:
            self.board.notes[current] = text
            self.log(f'{self.name(current)}: {text}')
            self.board.redraw()

    def end_combat(self):
        if self.combat:
            self.log(f'Fin del combate tras {self.combat.round} ronda(s).')
        self.combat = None
        self.board.ready.clear()
        self.attack_tool.setChecked(False)
        self.board.arrows.clear()
        self.board.defending.clear()
        self.board.notes.clear()
        self.board.set_current(None)
        self.update_combat_controls()
        self.share()

    def mark_character(self, item):
        state = self.project.char_state(item.data(Qt.ItemDataRole.UserRole))
        marked = item.checkState() == Qt.CheckState.Checked
        if state['mesa'] != marked:
            state['mesa'] = marked
            self.save()
            self.rebuild_board()

    def rebuild_board(self):
        rels = self.project.characters if self.project else []
        self.board.set_cards([(rel, self.project.char_state(rel)) for rel in rels if self.project.char_state(rel)['mesa']],
                             self.card_changed, self.open_character)
        self.refresh_links()
        self.update_combat_controls()  # quien entra o sale de la mesa entra o sale del combate

    def refresh_links(self):
        """Relaciones sacadas de los enlaces de cada ficha a otras ([Nombre](<Nombre.md>))."""
        rels = [self.chars.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.chars.count())]
        links = []
        for rel in rels:
            if Path(rel).suffix.lower() in TEXTS:
                try:
                    text = self.project.path(rel).read_text(encoding='utf-8')
                except (OSError, UnicodeDecodeError):
                    continue
                links += [(rel, f'personajes/{name}', label) for name, label in relations(text)
                          if f'personajes/{name}' in rels]
                self.subtitles[rel], self.armors[rel] = summary(text), armor(text)
                sync_resources(self.project.char_state(rel), text)
                self.board.looks[rel] = look(text, self.project.char_state(rel))
            else:
                self.board.looks[rel] = look('', self.project.char_state(rel))
        self.board.folder = self.project.folder
        self.board.set_links(links)
        for card in self.board.cards.values():
            card.refresh()
            card.update()
        self.refresh_roster()

    def set_portrait(self):
        if not (self.project and self.shown):
            return
        source, _ = QFileDialog.getOpenFileName(self, 'Retrato del personaje', str(Path.home()),
                                                'Imágenes (*.png *.jpg *.jpeg *.webp *.gif)')
        if source:
            rel = self.shown.data(Qt.ItemDataRole.UserRole)
            try:
                self.project.char_state(rel)['retrato'] = self.project.import_file(Path(source), 'imagenes')
            except OSError as error:
                self.statusBar().showMessage(f'No se pudo copiar el retrato: {error}')
                return
            self.look_changed()

    def set_color(self):
        if not (self.project and self.shown):
            return
        rel = self.shown.data(Qt.ItemDataRole.UserRole)
        current = self.board.looks.get(rel, {}).get('color') or self.colors.accent
        color = QColorDialog.getColor(QColor(current), self, 'Color del personaje')
        if color.isValid():
            self.project.char_state(rel)['color'] = color.name()
            self.look_changed()

    def look_changed(self):
        self.save()
        self.refresh_links()
        self.show_character(self.shown)
        self.share()

    def open_character(self, rel):
        if not self.main_view():
            self.show_popup(self.project.path(rel))
            return
        for i in range(self.chars.count()):
            if self.chars.item(i).data(Qt.ItemDataRole.UserRole) == rel:
                self.chars.setCurrentRow(i)
                self.show_character(self.chars.item(i))
                self.chars_dock.show()
                self.chars_dock.raise_()

    def show_popup(self, path):
        """Ficha o nota entera encima de la mesa de personajes o del mapa de notas, sin salir de ellos."""
        if self.table_action.isChecked():  # en modo mesa se vería proyectado: fichas y notas, fuera del modo mesa
            self.table_bar.wake('Fichas y notas, fuera del modo mesa: se verían proyectadas.')
            return
        if self.popup is None:
            self.popup = QDialog(self)
            self.popup.resize(640, 820)
            self.popup_view = QTextBrowser(openLinks=False)
            self.popup_view.anchorClicked.connect(self.follow_link)
            QVBoxLayout(self.popup).addWidget(self.popup_view)
        self.popup.setWindowTitle(path.stem)
        try:
            text = path.read_text(encoding='utf-8') if path.suffix.lower() in TEXTS else None
            if text is None:
                self.popup_view.setPlainText('Esta ficha se abre desde el mapa (F6 para volver).')
            elif path.suffix.lower() == '.md':
                self.render_sheet(self.popup_view, path)
            else:
                plain_view(self.popup_view, '')
                self.popup_view.setPlainText(text)
        except (OSError, UnicodeDecodeError) as error:
            self.popup_view.setPlainText(f'No se puede leer: {error}')
        self.popup.show()
        self.popup.raise_()

    def follow_link(self, url):
        if url.scheme() == 'nota':
            self.open_link_name(unquote(url.path()))
            return
        rel = f'personajes/{url.fileName()}'
        if self.project and rel in self.project.characters:
            self.open_character(rel)
        else:
            QDesktopServices.openUrl(url)

    def show_character(self, item, _previous=None):
        self.shown = item
        self.sheet_box.setVisible(item is not None)
        if item is None:
            self.sheet.clear()
            self.edit_button.setEnabled(False)
            return
        path = self.char_path(item)
        suffix = path.suffix.lower()
        self.edit_button.setEnabled(suffix in TEXTS)
        editing = suffix in TEXTS and self.edit_button.isChecked()
        self.sheet.setVisible(not editing)
        self.sheet_edit.setVisible(editing)
        try:
            if editing:
                self.sheet_edit.blockSignals(True)  # cargar no es editar: que no lo vuelva a escribir
                self.sheet_edit.setPlainText(path.read_text(encoding='utf-8'))
                self.sheet_edit.blockSignals(False)
            elif suffix == '.md':
                self.render_sheet(self.sheet, path)
            elif suffix in TEXTS:
                self.sheet.setPlainText(path.read_text(encoding='utf-8'))
            elif suffix in IMAGES:
                self.sheet.setHtml(f'<img src="{QUrl.fromLocalFile(str(path)).toString()}" width="320">')
            else:
                self.sheet.setPlainText('Doble clic para abrirla con su programa.')
        except (OSError, UnicodeDecodeError) as error:
            self.sheet.setPlainText(f'No se puede leer: {error}')

    def save_sheet(self):
        """Se guarda en cada cambio, como el proyecto."""
        item = self.shown
        if item:
            try:
                write_atomic(self.char_path(item), self.sheet_edit.toPlainText())
                self.refresh_links()
                self.save()  # los recursos siguen a la ficha, y a quien la vea le llega
            except OSError as error:
                self.statusBar().showMessage(f'No se pudo guardar la ficha: {error}')

    def create_character(self):
        templates = {t.stem: t for t in TEMPLATES.glob('*.md')} | self.mod_templates
        if not templates:
            QMessageBox.warning(self, 'Nueva ficha', f'No hay plantillas en {TEMPLATES}.')
            return
        kind, ok = QInputDialog.getItem(self, 'Nueva ficha', 'Tipo de ficha:', sorted(templates), 0, False)
        if not ok:
            return
        name, ok = QInputDialog.getText(self, 'Nueva ficha', 'Nombre del personaje:')
        name = name.strip()
        if not ok or not name or (not self.project and not self.new_project()):
            return
        try:
            self.add_character(self.project.new_character(templates[kind], name))
        except OSError as error:
            QMessageBox.warning(self, 'Nueva ficha', f'No se pudo crear: {error}')
            return
        self.save()
        self.refresh_links()
        self.open_character(self.project.characters[-1])
        self.edit_button.setChecked(True)  # recién creada: se abre para rellenarla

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

    def load(self, project, unlocked=False):
        """Abre la partida (pide la contraseña de máster si tiene y no se ha dado ya). False si no se abre."""
        if not (unlocked or self.unlock(project)):
            return False
        if self.combat:
            self.end_combat()  # el registro se cierra en la sesión donde empezó
        self.project = None  # que vaciar las listas no guarde un proyecto vacío
        self.slides.clear()
        self.show_character(None)
        self.chars.clear()
        self.roster.clear()
        self.scenes.clear()
        self.project = project
        for scene in project.scenes:
            self.add_slide(scene)
        for rel in project.characters:
            self.add_character(rel)
        self.setWindowTitle(f'{project.folder.stem} · Mesa de juego')
        old = project.path('notas.md')
        if old.is_file() and not self.notes_dir().exists():  # de la versión con una sola nota
            try:
                self.notes_dir().mkdir()
                old.rename(self.note_path('Notas de la sesión'))
            except OSError:
                pass
        self.notes_box.setEnabled(True)
        self.refresh_note_list()
        self.rebuild_board()
        QSettings('mesa-de-juego', 'mesa').setValue('ultimo', str(project.folder.resolve()))
        remember_table(project.folder)
        self.slides.setCurrentRow(0 if project.scenes else -1)
        self.show_scene()
        return True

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
        self.share()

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
        self.refresh_links()

    def closeEvent(self, event):
        self.projector.close()
        if self.player:
            self.player.close()
        if self.server:
            self.server.cerrar()
        super().closeEvent(event)


def sway(command):
    """Orden a Sway; True si se cumplió. Si falla, el proyector se queda donde esté (nunca rompe el programa)."""
    try:
        result = subprocess.run(['swaymsg', '-r', command], capture_output=True, text=True, timeout=3, check=False)
        return all(r.get('success') for r in json.loads(result.stdout))
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return False


def remember_table(folder):
    """Mesas abiertas como máster fuera de Documentos/Mesa de juego: salen en la pantalla de inicio."""
    settings = QSettings('mesa-de-juego', 'mesa')
    folder = str(Path(folder).resolve())
    recent = [f for f in (settings.value('recientes') or []) if isinstance(f, str) and f != folder]
    settings.setValue('recientes', [folder] + recent[:11])


def local_tables():
    """Mesas de este ordenador para administrar: las de Documentos/Mesa de juego y las abiertas antes, la última primero."""
    found = {p.resolve() for p in PROJECTS.glob('*.mesa') if (p / 'proyecto.json').is_file()} if PROJECTS.is_dir() else set()
    found |= {Path(f) for f in (QSettings('mesa-de-juego', 'mesa').value('recientes') or [])
              if isinstance(f, str) and (Path(f) / 'proyecto.json').is_file()}
    return sorted(found, key=lambda p: (p / 'proyecto.json').stat().st_mtime, reverse=True)


def first_run():
    """Primera vez: copia la campaña de ejemplo a las sesiones del usuario y la abre, para probar sin preparar nada."""
    target = PROJECTS / EXAMPLE.name
    try:
        if not target.exists():
            shutil.copytree(EXAMPLE, target)
        return str(target)
    except OSError:
        return None


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Mesa de juego')
    theme = load_theme()
    apply_palette(app, theme[0])
    if '--jugador' in sys.argv:  # solo la app del jugador (acceso directo para los jugadores)
        from jugador import Jugador
        window = Jugador(theme)
        window.show()
        window.conectar()
        sys.exit(app.exec())
    if len(sys.argv) > 1:  # una carpeta .mesa: directo a administrarla
        window = Mesa(theme)
        window.show()
        try:
            window.load(Project(sys.argv[1]))
        except (OSError, ValueError) as error:
            window.statusBar().showMessage(f'No se pudo abrir {sys.argv[1]}: {error}')
        sys.exit(app.exec())
    from inicio import Inicio  # aquí: inicio importa de mesa
    if not local_tables():
        first_run()  # la primera vez, la campaña de ejemplo para probar sin preparar nada
    start = Inicio(theme)
    if start.exec() != QDialog.DialogCode.Accepted or not start.choice:
        sys.exit(0)
    kind, what = start.choice
    if kind == 'master':
        window = Mesa(theme)
        window.show()
        window.load(what, unlocked=True)
    else:
        from jugador import Jugador
        window = Jugador(theme)
        window.show()
        if what:
            window.entrar(what)
        else:
            window.conectar()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
