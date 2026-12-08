"""App del jugador: se conecta a la mesa del máster. Tres columnas: sus notas (y las que le enseña el máster),
el mapa en vivo (escena y mesa de personajes) y su ficha con los recursos que gasta y los descansos.
El espejo de cada partida se guarda en Partidas/<partida>.mesa; sus notas, en mis-notas/ dentro (el máster no las ve)."""
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
                               QTextBrowser, QWidget)

from marco import attach_frame
from mesa import (ATTACK, DICE, GOLD, HEAL, PROJECTS, Board, Project, Stage, attacks, changes, inventory, linkify, show_sheet, paint_backdrop,
                  panel, parse_dice, write_atomic)
from red import PUERTO, Cliente

MIRRORS = PROJECTS / 'Partidas'


class Jugador(QMainWindow):
    def __init__(self, theme):
        super().__init__()
        self.colors, self.traits, self.wallpaper, _ = theme
        self.backdrop, self.backdrop_cache = QPixmap(str(self.wallpaper)), None
        self.setWindowTitle('Mesa de juego · jugador')
        self.resize(1700, 980)
        self.carpeta, self.vista = None, None
        central = QWidget()
        row = QHBoxLayout(central)
        row.addWidget(self.build_notes())
        box, lay = panel()
        row.addWidget(box, 1)
        row.addWidget(self.build_sheet())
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
        self.board.readonly = True
        # Solo mirar: ni arrastrar tarjetas ni tocar la vida (la rueda sigue moviendo el scroll de debajo).
        self.board.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        scroll = QScrollArea(widgetResizable=True, frameShape=QScrollArea.Shape.NoFrame)
        scroll.setWidget(self.board)
        scroll.viewport().setAutoFillBackground(False)
        lay.addWidget(scroll, 3)
        self.setCentralWidget(central)
        attach_frame(self, lambda: self.colors, lambda: self.traits)
        self.setContentsMargins(24, 22, 24, 24)
        self.client = Cliente(MIRRORS, self.ver, self.status.setText, self.dado)

    # ---------- notas: las suyas (se escriben) y las que el máster enseña (solo leer) ----------

    def build_notes(self):
        box, lay = panel()
        box.setFixedWidth(300)
        top = QHBoxLayout()
        top.addWidget(QLabel('<b>Notas</b>'), 1)
        self.new_button = QPushButton('Nueva…', enabled=False)
        self.new_button.clicked.connect(self.new_note)
        top.addWidget(self.new_button)
        lay.addLayout(top)
        self.notes = QListWidget(wordWrap=True)
        self.notes.currentItemChanged.connect(lambda *_: self.show_note())
        lay.addWidget(self.notes, 1)
        lay.addWidget(QLabel('Las tuyas arriba; «Máster» y «Ficha» te las enseña el máster.', objectName='muted', wordWrap=True))
        self.note_view = QTextBrowser(openLinks=False)
        self.note_editor = QPlainTextEdit(placeholderText='Tus notas: solo las ves tú.')
        self.note_editor.textChanged.connect(self.save_note)
        self.note_pages = QStackedWidget()
        self.note_pages.addWidget(self.note_view)
        self.note_pages.addWidget(self.note_editor)
        lay.addWidget(self.note_pages, 2)
        return box

    def own_dir(self):
        return self.carpeta / 'mis-notas'

    def refresh_notes(self):
        """Lista de notas: las suyas primero. Conserva la elegida; lo del máster se vuelve a leer (puede haber cambiado)."""
        v, folder = self.vista, self.carpeta
        entries = [('mia', p.stem, p) for p in sorted(self.own_dir().glob('*.md'))] if self.own_dir().is_dir() else []
        entries += [('master', 'Máster · ' + (folder / rel).stem, folder / rel) for rel in v['notas'] if (folder / rel).is_file()]
        entries += [('ficha', 'Ficha · ' + (folder / rel).stem, folder / rel) for rel in v['fichas']
                    if rel != v['mio'] and (folder / rel).is_file()]
        current = self.notes.currentItem()
        chosen = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.notes.blockSignals(True)
        self.notes.clear()
        for kind, label, path in entries:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, (kind, str(path)))
            self.notes.addItem(item)
            if (kind, str(path)) == chosen:
                self.notes.setCurrentItem(item)
        if self.notes.currentItem() is None and self.notes.count():
            self.notes.setCurrentRow(0)
        self.notes.blockSignals(False)
        now = self.notes.currentItem()
        if not now or now.data(Qt.ItemDataRole.UserRole) != chosen or chosen[0] != 'mia':
            self.show_note()  # la suya que se está escribiendo no se recarga

    def show_note(self):
        item = self.notes.currentItem()
        if not item:
            self.note_view.setMarkdown('Sin notas: pulsa «Nueva…» para escribir las tuyas.')
            self.note_pages.setCurrentWidget(self.note_view)
            return
        kind, path = item.data(Qt.ItemDataRole.UserRole)
        try:
            text = Path(path).read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError) as error:
            text = f'No se puede leer: {error}'
        if kind == 'mia':
            self.note_editor.blockSignals(True)  # cargar no es escribir
            self.note_editor.setPlainText(text)
            self.note_editor.blockSignals(False)
            self.note_pages.setCurrentWidget(self.note_editor)
        else:
            self.note_view.setMarkdown(linkify(text))
            self.note_pages.setCurrentWidget(self.note_view)

    def save_note(self):
        item = self.notes.currentItem()
        if item and item.data(Qt.ItemDataRole.UserRole)[0] == 'mia':
            try:
                write_atomic(Path(item.data(Qt.ItemDataRole.UserRole)[1]), self.note_editor.toPlainText())
            except OSError as error:
                self.status.setText(f'No se pudo guardar la nota: {error}')

    def new_note(self):
        name, ok = QInputDialog.getText(self, 'Nueva nota', 'Título de la nota:')
        name = name.strip().replace('/', '-')
        if not ok or not name or name.startswith('.'):
            return
        path = self.own_dir() / f'{name}.md'
        try:
            self.own_dir().mkdir(exist_ok=True)
            if not path.exists():
                path.write_text(f'# {name}\n\n', encoding='utf-8')
        except OSError as error:
            self.status.setText(f'No se pudo crear la nota: {error}')
            return
        self.refresh_notes()
        for i in range(self.notes.count()):
            if self.notes.item(i).data(Qt.ItemDataRole.UserRole) == ('mia', str(path)):
                self.notes.setCurrentRow(i)

    # ---------- su ficha: recursos que gasta (el máster los guarda) y descansos (el máster los permite) ----------

    def build_sheet(self):
        box, lay = panel()
        box.setFixedWidth(380)
        self.sheet_title = QLabel('<b>Tu personaje</b>', wordWrap=True)
        lay.addWidget(self.sheet_title)
        self.counters = QGridLayout()
        lay.addLayout(self.counters)
        rests = QHBoxLayout()
        self.rest_buttons = []
        for kind in ('corto', 'largo'):
            button = QPushButton(f'Descanso {kind}', visible=False)
            button.setToolTip('El máster tiene que permitirlo')
            button.clicked.connect(lambda _=False, k=kind: self.ask_rest(k))
            rests.addWidget(button)
            self.rest_buttons.append(button)
        lay.addLayout(rests)
        # Acciones: la tirada la hace el máster y todos ven el dado botar desde tu tarjeta.
        self.actions = QWidget(visible=False)
        grid = QGridLayout(self.actions)
        grid.setContentsMargins(0, 0, 0, 0)
        self.attack_button = QPushButton('⚔ Atacar…')
        self.attack_button.setToolTip('Eliges objetivo y arma; el máster decide si golpea')
        self.attack_button.clicked.connect(self.ask_attack)
        grid.addWidget(self.attack_button, 0, 0, 1, 2)
        # Turnos simultáneos: preparas tu acción y se resuelve a la vez que la de todos.
        self.ready_button = QPushButton('✔ Preparar otra acción…', visible=False)
        self.ready_button.clicked.connect(self.ask_ready)
        grid.addWidget(self.ready_button, 3, 0, 1, 4)
        self.dice_count = QSpinBox(minimum=1, maximum=20, suffix=' dados')
        self.dice_mod = QSpinBox(minimum=-20, maximum=20, prefix='mod ')
        grid.addWidget(self.dice_count, 0, 2, 1, 1)
        grid.addWidget(self.dice_mod, 0, 3, 1, 1)
        for k, sides in enumerate(DICE):
            button = QPushButton(f'd{sides}')
            button.clicked.connect(lambda _=False, n=sides: self.roll_dice(n))
            grid.addWidget(button, 1 + k // 4, k % 4)
        lay.addWidget(self.actions)
        self.sheet = QTextBrowser(openLinks=False)
        lay.addWidget(self.sheet, 1)
        return box

    def roll_dice(self, sides):
        mod = self.dice_mod.value()
        self.client.pide({'tipo': 'tirada', 'dados': f"{self.dice_count.value()}d{sides}{f'{mod:+d}' if mod else ''}"})

    def ask_attack(self):
        """Objetivo (de la mesa) y arma (de la tabla de ataques de tu ficha, o a mano). Tira el máster."""
        v, mine = self.vista, self.vista['mio']
        targets = [rel for rel in v['personajes'] if rel != mine]
        if not targets:
            self.status.setText('No hay a quién atacar en la mesa.')
            return
        try:
            weapons = attacks((self.carpeta / mine).read_text(encoding='utf-8'))
        except (OSError, UnicodeDecodeError):
            weapons = []
        dialog = QDialog(self, windowTitle='Atacar')
        form = QFormLayout(dialog)
        target = QComboBox()
        for rel in targets:
            target.addItem(Path(rel).stem, rel)
        weapon = QComboBox()
        weapon.addItems([w for w, *_ in weapons] + ['Otro'])
        bonus = QSpinBox(minimum=-20, maximum=30, prefix='+ ')
        damage = QLineEdit(placeholderText='1d8+3')
        kind = QLineEdit(placeholderText='cortante, fuego…')

        def pick(index):
            if index < len(weapons):
                bonus.setValue(weapons[index][1])
                damage.setText(weapons[index][2])
                kind.setText(weapons[index][3])

        weapon.currentIndexChanged.connect(pick)
        pick(0)
        for label, widget in (('Objetivo:', target), ('Arma:', weapon), ('Para golpear:', bonus), ('Daño:', damage),
                              ('Tipo de daño:', kind)):
            form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('⚔ Atacar')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if damage.text().strip() and not parse_dice(damage.text()):
            self.status.setText(f'«{damage.text()}» no es una tirada de daño (p. ej. 1d8+3).')
            return
        self.client.pide({'tipo': 'ataque', 'objetivo': target.currentData(), 'bonificador': bonus.value(),
                          'daño': damage.text().strip(), 'tipo_daño': kind.text().strip(),
                          'arma': weapon.currentText() if weapon.currentText() != 'Otro' else ''})
        self.status.setText(f'Atacas a {target.currentText()}: espera a que el máster decida…')

    def ask_ready(self):
        text, ok = QInputDialog.getText(self, 'Preparar acción', '¿Qué haces este asalto? (se revela cuando estén todos)')
        if ok and text.strip():
            self.client.pide({'tipo': 'listo', 'texto': text.strip()})

    def dado(self, quien, caras, tiradas, total):
        self.board.effects.throw(quien, caras, tiradas, str(total))

    def ask_rest(self, kind):
        self.client.pide({'tipo': 'descanso', 'cual': kind})
        self.status.setText(f'Pides un descanso {kind}: espera a que el máster responda…')

    def show_sheet(self):
        v, folder = self.vista, self.carpeta
        while self.counters.count():
            self.counters.takeAt(0).widget().deleteLater()
        mine = v['mio']
        for button in self.rest_buttons:
            button.setVisible(bool(mine))
        self.actions.setVisible(bool(mine))
        if not mine:
            self.sheet_title.setText('<b>Sin personaje</b>')
            self.sheet.setMarkdown('El máster aún no te ha dado personaje (en su ficha: Jugadores → Lo lleva).')
            return
        state = v['estado'].get(mine, {})
        pg = f"PG {state.get('pg', '?')}/{state.get('pg_max', '?')}" + (f" +{state['temp']}" if state.get('temp') else '')
        self.sheet_title.setText(f'<b style="font-size: 20px">{(folder / mine).stem}</b><br>{pg}'
                                 + (' · ' + ', '.join(state['estados']) if state.get('estados') else ''))
        for row, (name, (left, top)) in enumerate(state.get('recursos', {}).items()):
            minus, plus = QPushButton('−', enabled=left > 0), QPushButton('+', enabled=left < top)
            minus.clicked.connect(lambda _=False, n=name, x=left - 1: self.client.pide({'tipo': 'recurso', 'nombre': n, 'valor': x}))
            plus.clicked.connect(lambda _=False, n=name, x=left + 1: self.client.pide({'tipo': 'recurso', 'nombre': n, 'valor': x}))
            for col, widget in enumerate((QLabel(name), minus, QLabel(f'<b>{left}</b>/{top}',
                                          alignment=Qt.AlignmentFlag.AlignCenter), plus)):
                self.counters.addWidget(widget, row, col)
        try:
            text = (folder / mine).read_text(encoding='utf-8')
            notes = {Path(rel).stem: (folder / rel).read_text(encoding='utf-8') for rel in v['notas'] if (folder / rel).is_file()}
            show_sheet(self.sheet, text, Path(mine).stem, v.get('aspecto', {}).get(mine, {}), folder, self.board.traits,
                       inventory(Path(mine).stem, text, notes, {Path(r).stem for r in v['personajes'] + [mine]}))
        except (OSError, UnicodeDecodeError):
            self.sheet.setMarkdown('Tu ficha no es de texto: pídesela al máster.')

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
        old = self.vista if self.carpeta == carpeta else None
        self.carpeta, self.vista = carpeta, vista
        self.new_button.setEnabled(True)
        project = Project(carpeta)
        self.setWindowTitle(f'{carpeta.stem} · Mesa de juego · jugador')
        self.stage.show_image(carpeta / vista['escena'] if vista['escena'] else self.wallpaper)
        self.board.looks, self.board.folder = vista.get('aspecto', {}), carpeta
        self.board.set_cards([(rel, project.char_state(rel)) for rel in project.characters],
                             lambda: None, lambda _: None)
        self.board.set_links([tuple(x) for x in vista.get('ramas', [])])
        self.board.set_initiative(vista.get('iniciativa', False))
        self.board.arrows = [tuple(x[:2]) for x in vista.get('flechas', [])]
        self.board.arrow_labels = {tuple(x[:2]): x[2] for x in vista.get('flechas', []) if len(x) > 2 and x[2]}
        self.board.ready = set(vista.get('listos', []))
        together = vista.get('simultaneo', False)
        self.attack_button.setText('⚔ Preparar ataque…' if together else '⚔ Atacar…')
        self.ready_button.setVisible(together and bool(vista['mio']))
        self.board.set_current(vista.get('turno'))
        self.refresh_notes()
        self.show_sheet()
        self.animate(changes(old, vista, vista['mio']) if old else [])

    def animate(self, found):
        """Cada cosa que hace el máster sale con su animación: daño, curación, estados, flechas y turno."""
        fx, colors = self.board.effects, self.colors
        for kind, rel, text in found:
            if kind == 'daño':
                fx.flash(rel, ATTACK)
                fx.float_text(rel, text, ATTACK)
            elif kind == 'cura':
                fx.flash(rel, HEAL)
                fx.float_text(rel, text, HEAL)
            elif kind == 'estado':
                fx.float_text(rel, text, colors.accent)
            elif kind == 'flecha':
                self.board.grow_arrow(rel, text)
            elif kind == 'turno':
                fx.float_text(rel, text, GOLD if text == '¡Te toca!' else colors.text, big=True)
                if text == '¡Te toca!':
                    self.status.setText('¡Te toca!')
                    QApplication.alert(self)  # parpadea en la barra de tareas si la ventana está detrás
