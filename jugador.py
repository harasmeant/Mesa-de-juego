"""App del jugador: se conecta a la mesa del máster. Tres columnas: sus notas (y las que le enseña el máster),
el mapa en vivo (escena y mesa de personajes) y su ficha con los recursos que gasta y los descansos.
El espejo de cada partida se guarda en Partidas/<partida>.mesa; sus notas, en mis-notas/ dentro (el máster no las ve)."""
import json
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
                               QTextBrowser, QWidget)

from marco import attach_frame
from mesa import (ATTACK, DICE, load_skins, skin_icon, skin_ok, GOLD, HEAL, PROJECTS, Board, Project, Stage, attacks, changes, inventory, linkify, show_sheet, paint_backdrop,
                  panel, parse_dice, write_atomic)
from red import Cliente, descodifica

MIRRORS = PROJECTS / 'Partidas'


def mis_mesas():
    """Mesas a las que se ha unido este ordenador: [{codigo, mesa, partida, usuario, llave}], la última primero."""
    try:
        data = json.loads(QSettings('mesa-de-juego', 'jugador').value('mesas', '[]'))
    except (TypeError, ValueError):
        data = []
    return [e for e in data if isinstance(e, dict) and isinstance(e.get('codigo'), str) and isinstance(e.get('usuario'), str)] \
        if isinstance(data, list) else []


def guarda_mesa(entry, keep=True):
    """La pone la primera (o la quita con keep=False). Una por mesa y nombre: un código nuevo sustituye al viejo."""
    rest = [e for e in mis_mesas() if (e.get('mesa'), e['usuario']) != (entry.get('mesa'), entry['usuario'])]
    QSettings('mesa-de-juego', 'jugador').setValue('mesas', json.dumps(([entry] if keep else []) + rest, ensure_ascii=False))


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
        again = QPushButton('Unirse a una mesa…')
        again.clicked.connect(lambda: self.conectar())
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
        self.joining, self.join_status = None, None  # la mesa a la que se está entrando (se guarda al entrar)
        self.client = Cliente(MIRRORS, self.ver, self.avisar, self.dado)
        self.client.al_llave = lambda llave: self.joining and self.joining.update(llave=llave)
        self.client.al_fallo = self.fallo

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
        self.skins = load_skins()
        self.dice_skin = QComboBox(toolTip='Piel de tus dados: la ven todos (añade las tuyas en recursos/dados)')
        self.dice_skin.setIconSize(QSize(28, 28))
        for name, skin in self.skins.items():
            self.dice_skin.addItem(skin_icon(skin, self.colors), name)
        self.dice_skin.setCurrentText(QSettings('mesa-de-juego', 'jugador').value('dado', 'Clásico'))
        self.dice_skin.currentTextChanged.connect(self.choose_skin)
        grid.addWidget(QLabel('Mis dados'), 4, 0)
        grid.addWidget(self.dice_skin, 4, 1, 1, 3)
        lay.addWidget(self.actions)
        self.sheet = QTextBrowser(openLinks=False)
        lay.addWidget(self.sheet, 1)
        return box

    def choose_skin(self, name):
        QSettings('mesa-de-juego', 'jugador').setValue('dado', name)
        self.send_skin()

    def send_skin(self):
        """Al máster, si su mesa no tiene ya la piel que elegiste (también al entrar en otra mesa)."""
        skin, v = self.skins.get(self.dice_skin.currentText()), self.vista
        if skin and v and v['mio'] and v.get('aspecto', {}).get(v['mio'], {}).get('dado') != skin:
            self.client.pide({'tipo': 'piel', 'piel': skin})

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

    def dado(self, quien, caras, tiradas, total, piel=None):
        self.board.effects.throw(quien, caras, tiradas, str(total), skin_ok(piel))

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

    def avisar(self, text):
        self.status.setText(text)
        if self.join_status:
            self.join_status.setText(text)

    def fallo(self, text, motivo):
        """No nos deja entrar: con la contraseña o la llave mal, otra vez la ventana de unirse, con el código puesto."""
        if motivo == 'llave' and self.joining:
            guarda_mesa(self.joining | {'llave': ''})  # esa llave ya no sirve
        if motivo in ('clave', 'llave', 'nombre') and self.joining and not self.join_status:
            entry = self.joining
            QTimer.singleShot(0, lambda: self.conectar(entry['codigo'], entry['usuario'], text))

    def conectar(self, code='', usuario='', aviso=''):
        """Unirse a una mesa: el código que pasa el máster, tu nombre en esa mesa y tu contraseña."""
        dialog = QDialog(self, windowTitle='Unirse a una mesa')
        dialog.setMinimumWidth(520)
        form = QFormLayout(dialog)
        field = QLineEdit(code, placeholderText='MESA-XXXXXX-XXXXXX-XXXXXX')
        find = QPushButton('Buscar la mesa')
        row = QHBoxLayout()
        row.addWidget(field, 1)
        row.addWidget(find)
        form.addRow('Código:', row)
        status = QLabel(aviso or 'Pon el código que te ha pasado el máster.', wordWrap=True, objectName='muted')
        form.addRow(status)
        who = QComboBox(enabled=False)
        password = QLineEdit(echoMode=QLineEdit.EchoMode.Password, enabled=False)
        remember = QCheckBox('Recordar en este ordenador (no guarda la contraseña)', checked=True)
        form.addRow('Tu nombre:', who)
        form.addRow('Contraseña:', password)
        form.addRow(remember)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        enter = buttons.button(QDialogButtonBox.StandardButton.Ok)
        enter.setText('Entrar')
        enter.setEnabled(False)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        target = {}

        def look():
            try:
                host, port, mesa = descodifica(field.text())
            except ValueError as error:
                status.setText(f'Ese código no vale ({error}): revísalo.')
                return
            target.update(host=host, port=port, mesa=mesa, codigo=field.text().strip().upper())
            enter.setEnabled(False)
            self.client.mira(host, port, mesa)

        def names(partida, nombres):
            target['partida'] = partida
            status.setText(f'Mesa «{partida}». Elige tu nombre y pon tu contraseña.' if nombres
                           else f'Mesa «{partida}», pero el máster aún no ha creado jugadores.')
            who.clear()
            who.addItems(nombres)
            who.setCurrentText(usuario)
            for widget in (who, password, enter):
                widget.setEnabled(bool(nombres))
            password.setFocus()

        field.returnPressed.connect(look)
        find.clicked.connect(look)
        self.client.al_nombres, self.join_status = names, status
        if code:
            QTimer.singleShot(0, look)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted and who.currentText()
        self.client.al_nombres, self.join_status = (lambda *a: None), None
        if not accepted:
            if self.client.hola.get('tipo') == 'quien':
                self.client.sock.abort()  # solo estábamos mirando
            return
        self.joining = {'codigo': target['codigo'], 'mesa': target['mesa'], 'partida': target.get('partida', ''),
                        'usuario': who.currentText(), 'llave': ''}
        self.client.entra(target['host'], target['port'], target['mesa'], who.currentText(), password.text(),
                          remember.isChecked())

    def entrar(self, entry):
        """Una de «Mis mesas»: con su llave, directo; sin llave, la ventana de unirse con el código y el nombre puestos."""
        try:
            host, port, mesa = descodifica(entry['codigo'])
        except ValueError:
            self.conectar()
            return
        if not entry.get('llave'):
            self.conectar(entry['codigo'], entry['usuario'])
            return
        self.joining = dict(entry)
        self.client.conectar(host, entry['usuario'], '', port, mesa, llave=entry['llave'])

    def ver(self, carpeta, vista):
        if self.joining:  # dentro: a «Mis mesas» (con su llave si la pidió)
            guarda_mesa(self.joining | {'partida': carpeta.stem})
            self.joining = None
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
        self.send_skin()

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
