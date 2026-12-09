"""Pruebas: python3 -m pytest -q  (o python3 test_mesa.py)."""
import tempfile
from pathlib import Path

from mesa import (DEFAULT_PARAMS, excerpt, separate, wikilink_labels, TEMPLATES, Combat, Project, apply_hp, armor, expand, linkify, load_mods, roll,
                  table_entries, wikilinks, build_prompt, new_scene, relations, summary, turn_order)


def test_prompt_follows_sliders():
    scene = new_scene('x.png')
    scene['params'] |= {'percussion': 0, 'winds': 95, 'tension': 90, 'tempo': 50}
    scene['intent'] = 'chase across the rooftops'
    prompt = build_prompt(scene)
    assert prompt.startswith('medieval folk, ')
    assert 'percussion' not in prompt          # a 0 se omite
    assert 'dominant flute and woodwinds' in prompt
    assert 'very tense and suspenseful' in prompt
    assert 'tempo' not in prompt               # en el centro no dice nada
    assert prompt.endswith('. chase across the rooftops')


def test_project_roundtrip_and_unique_imports():
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / 'taberna.png'
        source.write_bytes(b'png')
        project = Project.create(Path(tmp) / 'Sesion.mesa')
        first, second = project.import_file(source, 'imagenes'), project.import_file(source, 'imagenes')
        assert (first, second) == ('imagenes/taberna.png', 'imagenes/taberna_2.png')
        project.scenes = [new_scene(first) | {'params': {'winds': 80}}]  # parámetros incompletos
        project.characters = ['personajes/elfa.md']
        project.save()
        again = Project(project.folder)
        assert again.scenes[0]['params'] == DEFAULT_PARAMS | {'winds': 80}
        assert again.characters == ['personajes/elfa.md']


def test_new_character_from_every_template():
    with tempfile.TemporaryDirectory() as tmp:
        project = Project.create(Path(tmp) / 'Sesion.mesa')
        for template in TEMPLATES.glob('*.md'):
            rel = project.new_character(template, 'Elara')
            text = project.path(rel).read_text(encoding='utf-8')
            assert text.startswith('# Elara\n') and '{nombre}' not in text
        assert project.new_character(template, 'a/b') == 'personajes/a-b.md'  # sin subcarpetas por nombre
        assert len(list(TEMPLATES.glob('*.md'))) >= 3


def test_damage_spends_temporary_first_and_healing_caps():
    state = {'pg': 10, 'pg_max': 20, 'temp': 4}
    apply_hp(state, -6)
    assert (state['pg'], state['temp']) == (8, 0)
    apply_hp(state, -50)
    assert state['pg'] == 0
    apply_hp(state, 99)
    assert state['pg'] == 20


def test_relations_come_from_links_in_the_sheet():
    text = '# Brenna\n## Relaciones\n- Hermana de [Tobin](<Tobin Lanzagris.md>): la pequeña\n' \
           '- *Odia* a [Corvin](Corvin%20Hale.md) y a [Tobin](<Tobin Lanzagris.md>) los lunes\n[web](https://x.org)'
    assert relations(text) == [('Tobin Lanzagris.md', 'Hermana de'), ('Corvin Hale.md', 'Odia a'),
                               ('Tobin Lanzagris.md', 'Odia a Corvin y a')]


def test_state_defaults_and_survives_save():
    with tempfile.TemporaryDirectory() as tmp:
        project = Project.create(Path(tmp) / 'Sesion.mesa')
        project.char_state('personajes/a.md')['pg'] = 3
        project.save()
        state = Project(project.folder).char_state('personajes/a.md')
        assert state['pg'] == 3 and state['estados'] == [] and state['mesa'] is False


def test_summary_is_the_first_line_of_the_sheet():
    assert summary('# Brenna\n\n**Clase y nivel:** Guerrera 3 (Campeona) · **Especie:** Humana') == 'Guerrera 3 (Campeona)'
    assert summary('# Corvin\n\n*El Obispo Gris · humano · villano*') == 'El Obispo Gris'
    assert summary('# Nadie\n## Notas\n') == ''
    assert armor('**Clase de armadura:** 18 (cota de malla) · **Iniciativa:** +1') == '18'
    assert armor('# Sin armadura') == ''


def test_rounds_follow_the_fair_turn_tables():
    two = [turn_order({'a': 9, 'b': 3}, r)[0] for r in range(1, 9)]
    assert two == ['a', 'b', 'b', 'a', 'b', 'a', 'a', 'b']  # ABBA BAAB: quién abre cada ronda
    three = {'a': 18, 'b': 12, 'c': 5}
    assert [turn_order(three, r) for r in range(1, 4)] == [['a', 'b', 'c'], ['c', 'b', 'a'], ['c', 'b', 'a']]  # ABC CBA | CBA…
    thirteen = {chr(97 + i): 30 - i for i in range(13)}
    assert ''.join(turn_order(thirteen, 5)) == 'ghfiejdkclbma'  # fila 3a de la tabla de 13
    assert turn_order(three, 201) == turn_order(three, 1)  # tras 200 rondas vuelve a empezar
    assert turn_order({'y': 10, 'x': 10}, 1) == ['x', 'y']  # empate estable
    assert len(turn_order({str(i): i for i in range(30)}, 2)) == 30  # más de 24: sin tabla, pero funciona


def test_combat_turns_and_sync():
    combat = Combat({'a': 18, 'b': 12, 'c': 5})
    turns = [combat.current()] + [(combat.advance(), combat.current())[1] for _ in range(5)]
    assert turns == ['a', 'b', 'c', 'c', 'b', 'a']  # ronda 1 (ABC) y ronda 2 (CBA)
    assert combat.round == 2
    combat.sync({'a': 18, 'c': 5, 'd': 30})  # sale b, entra d: sigue siendo el turno de a
    assert combat.current() == 'a'


def test_roll_sums_dice_and_modifier():
    import random
    rolls, total = roll(3, 6, 2, random.Random(7))
    assert len(rolls) == 3 and all(1 <= r <= 6 for r in rolls) and total == sum(rolls) + 2
    assert {roll(1, 20)[0][0] for _ in range(2000)} == set(range(1, 21))  # salen todas las caras


def test_wikilinks_like_prosperus():
    text = 'Ver [[Muelle de Salmuera]] y [[Corvin Hale|el obispo]]; otra vez [[Muelle de Salmuera#Llegada]].'
    assert wikilinks(text) == ['Muelle de Salmuera', 'Corvin Hale']
    assert '[el obispo](nota:Corvin%20Hale)' in linkify(text)
    assert wikilink_labels('[[A]] y [[B|lo persigue]] y [[B]]') == [('A', ''), ('B', 'lo persigue')]
    assert excerpt('# Muelle\n\nPuerto **pobre**, ver [[Faro|el faro]].') == 'Puerto pobre, ver el faro.'


def test_tables_expand_references_and_dice():
    import random
    tables = {'Nombre': ['Ada', 'Bo'], 'PNJ': ['{Nombre} con {2d6} monedas'], 'Bucle': ['{Bucle}']}
    rng = random.Random(1)
    text = expand('{PNJ} y {Nada}', tables, rng)
    name, rest = text.split(' con ')
    assert name in ('Ada', 'Bo') and 2 <= int(rest.split()[0]) <= 12 and text.endswith('monedas y {Nada}')
    assert expand('{Bucle}', tables, rng) == '{Bucle}'  # no se cuelga
    assert table_entries('# T\nintro\n- uno\n-  \n- dos') == ['uno', 'dos']


def test_mods_load_tables_and_templates():
    with tempfile.TemporaryDirectory() as tmp:
        mod = Path(tmp) / 'Mi mod'
        (mod / 'tablas').mkdir(parents=True)
        (mod / 'plantillas').mkdir()
        (mod / 'tablas' / 'Clima.md').write_text('# Clima\n- Niebla\n- Lluvia', encoding='utf-8')
        (mod / 'plantillas' / 'Barco.md').write_text('# {nombre}', encoding='utf-8')
        tables, templates, origin = load_mods([tmp, Path(tmp) / 'no-existe'])
        assert tables == {'Clima': ['Niebla', 'Lluvia']} and origin['Clima'] == 'Mi mod'
        assert templates['Barco'].name == 'Barco.md'


def test_separate_pulls_overlapping_labels_apart():
    from PySide6.QtCore import QPointF, QRectF, QSize
    spots = {'a': QPointF(100, 100), 'b': QPointF(110, 102), 'c': QPointF(300, 300)}
    sizes = {k: QSize(80, 24) for k in spots}
    out = separate(spots, sizes, {'a'}, QRectF(0, 0, 400, 400))
    assert out['a'] == QPointF(100, 100)  # la fija no se mueve
    assert abs(out['b'].x() - 100) >= 80 or abs(out['b'].y() - 100) >= 24  # ya no se pisan
    assert out['c'] == QPointF(300, 300)



def test_network_paths_and_lines():
    from red import lineas, segura
    assert segura('imagenes/taberna.png') and segura('personajes/Elfa.md')
    for bad in ('proyecto.json', '../x.png', 'imagenes/../../x', '/etc/passwd', 'imagenes\\..\\x', 'C:/x', None, 'imagenes'):
        assert not segura(bad), bad
    buf = bytearray()
    assert lineas(buf, b'{"a": 1}\n{"b"', 100) == [{'a': 1}]
    assert lineas(buf, b': 2}\n', 100) == [{'b': 2}]
    for junk in (b'[1]\n', b'no\n', b'x' * 200):
        try:
            lineas(bytearray(), junk, 100)
            assert False, junk
        except ValueError:
            pass


def test_resources_follow_the_sheet_and_rests():
    from mesa import DEFAULT_STATE, rest, resources, sync_resources
    sheet = '## Recursos\n- Maná: 12/12 (largo)\n- **Ki:** 3/3 (corto)\n- Inspiración: 0/1\n- Nota sin números\n'
    assert resources(sheet) == {'Maná': (12, 12, 'largo'), 'Ki': (3, 3, 'corto'), 'Inspiración': (0, 1, '')}
    state = dict(DEFAULT_STATE, recursos={'Maná': [4, 12], 'Ki': [9, 9], 'Viejo': [1, 1]}, pg=2, pg_max=20)
    sync_resources(state, sheet)
    assert state['recursos'] == {'Maná': [4, 12], 'Ki': [3, 3], 'Inspiración': [0, 1]}  # nunca sobre el máximo
    state['recursos']['Ki'][0] = 0
    rest(state, sheet, 'corto')
    assert state['recursos']['Ki'] == [3, 3] and state['recursos']['Maná'] == [4, 12] and state['pg'] == 2
    rest(state, sheet, 'largo')
    assert state['recursos'] == {'Maná': [12, 12], 'Ki': [3, 3], 'Inspiración': [1, 1]} and state['pg'] == 20


def test_dice_attacks_and_what_to_animate():
    from mesa import attacks, bounce, changes, parse_dice
    assert parse_dice('2d6+3') == (2, 6, 3) and parse_dice('D20') == (1, 20, 0) and parse_dice('1d8 - 1') == (1, 8, -1)
    assert parse_dice('100d6') is None and parse_dice('1d1') is None and parse_dice('fuego') is None
    sheet = '| Arma | Ataque | Daño y tipo |\n|---|---|---|\n| Espada larga | +5 | 1d8+3 cortante |\n| Daga | -1 | 1d4 |\n'
    assert attacks(sheet) == [('Espada larga', 5, '1d8+3', 'cortante'), ('Daga', -1, '1d4', '')]
    assert bounce(0) == 0 and bounce(1) == 0 and bounce(.225) == 1 and 0 < bounce(.6) < bounce(.225)
    old = {'estado': {'a': {'pg': 10, 'estados': ['Cegado']}}, 'turno': 'a', 'flechas': []}
    new = {'estado': {'a': {'pg': 4, 'estados': ['Envenenado']}}, 'turno': 'b', 'flechas': [['b', 'a', '7 cortante']]}
    assert changes(old, new, mine='b') == [('daño', 'a', '-6'), ('estado', 'a', '+Envenenado'),
                                           ('estado', 'a', '−Cegado'), ('turno', 'b', '¡Te toca!'), ('flecha', 'b', 'a')]
    assert changes(new, new) == []


def test_simultaneous_turns_resolve_together():
    from mesa import Volley
    v = Volley(['a', 'b', 'c'])
    assert v.current() is None and not v.complete()
    assert not v.prepare('a', {'texto': 'x'})
    v.prepare('a', {'texto': 'cambia de idea'})  # se puede cambiar hasta resolver
    v.prepare('b', {'objetivo': 'c'})
    v.sync(['a', 'b'])  # c sale de la mesa: con a y b ya están todos
    assert v.complete()
    assert v.take() == [('a', {'texto': 'cambia de idea'}), ('b', {'objetivo': 'c'})] and v.round == 1
    assert v.take() == [] and v.prepare('b', {'texto': 'y'}) and v.round == 2  # la primera acción abre ronda nueva


def test_players_see_only_the_branches_they_know():
    from red import vista
    with tempfile.TemporaryDirectory() as tmp:
        project = Project.create(Path(tmp) / 'Sesion.mesa')
        a, b, c = 'personajes/A.md', 'personajes/B.md', 'personajes/C.md'
        project.characters = [a, b, c]
        for rel in project.characters:
            project.char_state(rel)['mesa'] = True
        project.char_state(a)['jugador'] = 'Ana'
        links = [(a, b, 'Hermana de'), (c, a, 'Quiere muerta a'), (c, b, 'Hundió el barco de')]
        assert vista(project, '', None, False, 'Ana', ramas=links)['ramas'] == [[a, b, 'Hermana de']]  # solo su ficha
        project.link_view[f'{c}>{b}'] = ['Ana']  # el máster le enseña una suelta
        assert [x[2] for x in vista(project, '', None, False, 'Ana', ramas=links)['ramas']] == ['Hermana de', 'Hundió el barco de']
        project.char_state(c)['ven'] = ['*']  # ve la ficha de C: todas sus ramas
        assert len(vista(project, '', None, False, 'Luis', ramas=links)['ramas']) == 2
        project.save()
        assert Project(project.folder).link_view == {f'{c}>{b}': ['Ana']}


def test_bags_say_what_each_one_carries():
    from mesa import bags, holder, inventory
    from red import vista
    notes = {'Mochila de Brenna': '# Mochila\n\n- Está en: [[Brenna|la lleva]]\n\n## Dentro\n\n- [[Cuerda]] de 15 m\n- Antorcha\n',
             'Bolsa de contención': '- Está en: [[Mochila de Brenna]]\n\n## Dentro\n- [[Poción]]\n\n## Notas\n- no cuenta\n',
             'Armario': '- Está en: [[La Vela Gris]]\n## Dentro\n- [[Espada larga]]\n',
             'La Vela Gris': 'Una posada.'}
    found, people = bags(notes), {'Brenna', 'Tobin'}
    assert set(found) == {'Mochila de Brenna', 'Bolsa de contención', 'Armario'}
    assert found['Bolsa de contención'] == ('Mochila de Brenna', ['[[Poción]]'])
    assert holder('Bolsa de contención', found, people) == 'Brenna'  # bolsa dentro de la mochila
    assert holder('Armario', found, people) is None                   # se quedó en la posada
    assert holder('Bucle', {'Bucle': ('Bucle', [])}, people) is None   # una bolsa dentro de sí misma no cuelga
    text = inventory('Brenna', '## Equipo\n- [[Espada larga]]\n- [[Cuerda]]', notes, people)
    assert '- [[Cuerda]] de 15 m' in text and '(dentro de [[Mochila de Brenna]])' in text
    assert '- [[Espada larga]]: en [[Armario]]' in text   # la enlaza su ficha pero no la lleva
    assert inventory('Tobin', '', notes, people) == ''
    with tempfile.TemporaryDirectory() as tmp:
        project = Project.create(Path(tmp) / 'Sesion.mesa')
        project.characters = ['personajes/Brenna.md']
        project.char_state('personajes/Brenna.md')['jugador'] = 'Ana'
        holders = {'notas/Mochila de Brenna.md': 'personajes/Brenna.md'}
        assert vista(project, '', None, False, 'Ana', bolsas=holders)['notas'] == ['notas/Mochila de Brenna.md']
        assert vista(project, '', None, False, 'Luis', bolsas=holders)['notas'] == []


def test_character_look_from_class_species_and_master():
    from mesa import look, stat_table
    brenna = '# Brenna\n\n**Clase y nivel:** Guerrera 3 · **Especie:** Elfa\n\n## Historia\nBruja no.'
    assert look(brenna, {}) == {'color': '#b5493c', 'adornos': ['rombo', 'greca', 'hoja'], 'retrato': '', 'dado': None}  # la historia no cuenta
    assert look(brenna, {'color': '#123456', 'retrato': 'imagenes/b.png'})['color'] == '#123456'  # manda el máster
    assert look('*El Señor de las Velas Ahogadas · patrón de brujos*', {})['color'] == '#4f9e9a'  # criatura antes que clase
    assert look('Un tabernero', {}) == {'color': '', 'adornos': [], 'retrato': '', 'dado': None}
    text, stats = stat_table('Antes\n| FUE | DES | CON |\n|:-:|:-:|:-:|\n| 16 (+3) | 12 (+1) | 8 (−1) |\nDespués')
    assert text == 'Antes\nDespués' and stats == [('FUE', '16 (+3)'), ('DES', '12 (+1)'), ('CON', '8 (−1)')]
    assert stat_table('| Arma | +5 |\n|-|-|\n| x | y |') == ('| Arma | +5 |\n|-|-|\n| x | y |', [])


def test_player_mirror_follows_master():
    """Máster y jugador de verdad por la red (en este ordenador): clave, archivos que faltan y vista en vivo."""
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    from red import Cliente, Servidor, cifra, comprueba, manifiesto, vista
    app = QCoreApplication.instance() or QCoreApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / 'taberna.png'
        source.write_bytes(b'png' * 1000)
        old = Path(tmp) / 'jugador' / 'Sesion.mesa' / 'imagenes' / 'vieja.png'  # de una sesión anterior
        old.parent.mkdir(parents=True)
        old.write_bytes(b'ya no se ve')
        project = Project.create(Path(tmp) / 'master' / 'Sesion.mesa')
        image = project.import_file(source, 'imagenes')
        project.characters = ['personajes/Elfa.md', 'personajes/Orco.md']
        for name in ('Elfa', 'Orco'):
            project.path(f'personajes/{name}.md').write_text(f'# {name}\n', encoding='utf-8')
        project.char_state('personajes/Elfa.md').update(mesa=True, jugador='Ana')
        project.char_state('personajes/Orco.md')['ven'] = ['Luis']  # la ficha del orco solo la ve Luis
        (project.folder / 'notas').mkdir()
        for name in ('Pista', 'Secreto'):
            project.path(f'notas/{name}.md').write_text(name, encoding='utf-8')
        project.note_view = {'Pista': ['*'], 'Secreto': ['Luis']}
        project.players = {'Ana': cifra('secreto'), 'Luis': cifra('otro')}
        project.master_key = cifra('dm')
        project.save()
        server, seen, notes, asked = Servidor(lambda t: None, lambda *a: asked.append(a)), [], [], []
        assert server.escuchar(0)
        server.publicar(project.folder, lambda u: vista(project, image, None, False, u), project.players)

        def wait(check):
            loop = QEventLoop()
            timer = QTimer(interval=10)
            timer.timeout.connect(lambda: check() and loop.quit())
            timer.start()
            QTimer.singleShot(5000, loop.quit)
            loop.exec()
            return check()

        wrong = Cliente(Path(tmp) / 'mal', lambda *a: seen.append(a), notes.append)
        wrong.conectar('127.0.0.1', 'Ana', 'otra', server.tcp.serverPort())
        assert wait(lambda: any('Contraseña incorrecta' in n for n in notes)) and not seen
        rolled = []
        client = Cliente(Path(tmp) / 'jugador', lambda *a: seen.append(a), notes.append, lambda *a: rolled.append(a))
        client.conectar('127.0.0.1', 'Ana', 'secreto', server.tcp.serverPort())
        assert wait(lambda: seen)
        mirror, v = seen[-1]
        assert mirror.name == 'Sesion.mesa' and (mirror / image).read_bytes() == source.read_bytes()
        assert v['personajes'] == ['personajes/Elfa.md'] and server.nombres() == ['Ana']  # el orco no está en la mesa
        assert Project(mirror).characters == ['personajes/Elfa.md'] and v['mio'] == 'personajes/Elfa.md'
        assert set(manifiesto(mirror)) == {image, 'personajes/Elfa.md', 'notas/Pista.md'}  # ni el orco ni el secreto
        (mirror / 'mis-notas').mkdir()
        (mirror / 'mis-notas' / 'Mía.md').write_text('solo mía', encoding='utf-8')
        client.pide({'tipo': 'recurso', 'nombre': 'Maná', 'valor': 3})
        assert wait(lambda: asked) and asked[0] == ('Ana', {'tipo': 'recurso', 'nombre': 'Maná', 'valor': 3})
        server.difunde({'tipo': 'dado', 'quien': 'personajes/Elfa.md', 'caras': 20, 'tiradas': [17], 'total': 20,
                        'texto': 'Ana tira 1d20+3: 17 +3 = 20', 'piel': {'nombre': 'Oro'}})
        assert wait(lambda: rolled) and rolled[0] == ('personajes/Elfa.md', 20, [17], 20, {'nombre': 'Oro'})  # la piel viaja
        project.char_state('personajes/Elfa.md')['pg'] = 3  # cambio en vivo
        project.note_view['Pista'] = []  # el máster deja de enseñarla
        server.publicar(project.folder, lambda u: vista(project, image, 'personajes/Elfa.md', True, u), project.players)
        assert wait(lambda: seen[-1][1]['estado']['personajes/Elfa.md']['pg'] == 3)
        assert seen[-1][1]['turno'] == 'personajes/Elfa.md'
        assert not old.exists() and not (mirror / 'notas' / 'Pista.md').exists()
        assert (mirror / 'mis-notas' / 'Mía.md').exists()  # lo suyo no se toca
        text = (mirror / 'proyecto.json').read_text(encoding='utf-8')
        assert 'jugadores' not in text and 'Luis' not in text and 'Orco' not in text  # nada del máster
        assert comprueba('dm', Project(project.folder).master_key) and not comprueba('dm', cifra('otra'))
        server.publicar(project.folder, lambda u: vista(project, image, None, True, u), {})  # el máster le quita la cuenta
        assert wait(lambda: any('Ya no tienes cuenta' in n for n in notes))
        server.cerrar()
        app.processEvents()


def test_table_code_names_and_session_key():
    """Código de la mesa, lista de nombres, mesa equivocada y la llave de «recordar en este ordenador»."""
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    from red import Cliente, Servidor, cifra, codigo, comprueba, deriva, descodifica, partes, vista
    sal = '00ff' * 8
    old = sal + '$' + deriva('vieja', sal, 200_000).hex()  # una contraseña guardada con la versión anterior
    assert comprueba('vieja', old) and not comprueba('otra', old) and partes(old)[1] == 200_000
    assert partes(cifra('nueva'))[1] == 600_000 and comprueba('nueva', cifra('nueva'))
    assert partes('pbkdf2$999999999$00$00') is None and not comprueba('x', 'basura')
    code = codigo('100.101.7.42', 47470, '0badc0de')
    assert code.startswith('MESA-') and descodifica(code) == ('100.101.7.42', 47470, '0badc0de')
    assert descodifica(code.lower().replace('-', ' ').replace('0', 'o')) == descodifica(code)  # O por 0, sin guiones
    assert descodifica('192.168.1.5') == ('192.168.1.5', 47470, '')
    for bad in (code[:-1] + ('Z' if code[-1] != 'Z' else 'Y'), code[:-3], 'hola'):
        try:
            descodifica(bad)
            assert False, bad
        except ValueError:
            pass
    app = QCoreApplication.instance() or QCoreApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        project = Project.create(Path(tmp) / 'master' / 'Sesion.mesa')
        project.players = {'Ana': cifra('secreto'), 'Luis': old}
        project.save()
        assert Project(project.folder).ident == project.ident  # el identificador no cambia al reabrir
        server, saved = Servidor(lambda t: None, lambda *a: None), []
        server.al_recordar = lambda: saved.append(True)
        assert server.escuchar(0)
        server.publicar(project.folder, lambda u: vista(project, '', None, False, u), project.players, project.ident, project.keys)
        port = server.tcp.serverPort()

        def wait(check):
            loop = QEventLoop()
            timer = QTimer(interval=10)
            timer.timeout.connect(lambda: check() and loop.quit())
            timer.start()
            QTimer.singleShot(5000, loop.quit)
            loop.exec()
            return check()

        seen, notes, names, keys, fails = [], [], [], [], []
        client = Cliente(Path(tmp) / 'jugador', lambda *a: seen.append(a), notes.append)
        client.al_nombres = lambda partida, nombres: names.append((partida, nombres))
        client.al_llave, client.al_fallo = keys.append, lambda texto, motivo: fails.append(motivo)
        client.mira('127.0.0.1', port, 'ffffffff')  # el código de otra mesa
        assert wait(lambda: fails) and fails[-1] == 'mesa' and not names
        client.mira('127.0.0.1', port, project.ident)
        assert wait(lambda: names) and names[-1] == ('Sesion', ['Ana', 'Luis'])
        client.entra('127.0.0.1', port, project.ident, 'Ana', 'secreto', True)  # por la misma conexión
        assert wait(lambda: seen) and keys and saved and len(project.keys['Ana']) == 1
        assert keys[0] not in str(project.keys)  # en el .mesa, solo su huella
        client.sock.abort()
        assert wait(lambda: not server.nombres())
        seen.clear()
        again = Cliente(Path(tmp) / 'jugador', lambda *a: seen.append(a), notes.append)
        again.al_fallo = lambda texto, motivo: fails.append(motivo)
        again.conectar('127.0.0.1', 'Ana', '', port, project.ident, llave=keys[0])  # la próxima vez, sin contraseña
        assert wait(lambda: seen) and server.nombres() == ['Ana']
        project.keys.pop('Ana')  # le cambian la contraseña: las llaves dejan de valer
        server.echa('Ana', 'fuera')
        assert wait(lambda: not server.nombres())
        again.conectar('127.0.0.1', 'Ana', '', port, project.ident, llave=keys[0])
        assert wait(lambda: fails[-1] == 'llave')
        again.conectar('127.0.0.1', 'Nadie', 'x', port, project.ident)
        assert wait(lambda: fails[-1] == 'nombre')
        before = len(fails)
        for k in range(5):  # quien prueba contraseñas se queda un minuto sin poder
            again.conectar('127.0.0.1', 'Luis', f'mal{k}', port, project.ident)
            assert wait(lambda: len(fails) == before + k + 1) and fails[-1] == 'clave'
        again.conectar('127.0.0.1', 'Luis', 'vieja', port, project.ident)
        assert wait(lambda: fails[-1] == 'espera')
        server.fallos.clear()  # pasado el minuto, la vieja sigue valiendo
        again.conectar('127.0.0.1', 'Luis', 'vieja', port, project.ident)
        assert wait(lambda: server.nombres() == ['Luis'])
        server.cerrar()
        app.processEvents()


def test_dice_skins_load_and_reject_bad_colors():
    from mesa import load_skins, skin_ok
    skins = load_skins()
    assert {'Clásico', 'Oro', 'Obsidiana'} <= skins.keys() and 'Mi dado' not in skins  # la plantilla no sale
    assert all(skin_ok(s) == s for s in skins.values())
    good = {'nombre': ' Mi  dado ', 'relleno': '#112233', 'relleno2': '', 'borde': '#ffffff', 'numero': '#000000', 'grosor': 3}
    assert skin_ok(good)['nombre'] == 'Mi dado'
    assert skins['Bala de latón']['forma'] == 'bala' and skin_ok(good)['forma'] == ''
    for bad in ({'relleno': 'red'}, {'relleno2': '#12'}, {'grosor': 9}, {'grosor': True}, {'borde': '#fff; x'}, {'forma': 'esfera'}):
        assert skin_ok(good | bad) is None
    assert skin_ok('Oro') is None


if __name__ == '__main__':
    test_prompt_follows_sliders()
    test_project_roundtrip_and_unique_imports()
    test_new_character_from_every_template()
    test_damage_spends_temporary_first_and_healing_caps()
    test_relations_come_from_links_in_the_sheet()
    test_state_defaults_and_survives_save()
    test_summary_is_the_first_line_of_the_sheet()
    test_rounds_follow_the_fair_turn_tables()
    test_combat_turns_and_sync()
    test_roll_sums_dice_and_modifier()
    test_wikilinks_like_prosperus()
    test_tables_expand_references_and_dice()
    test_mods_load_tables_and_templates()
    test_separate_pulls_overlapping_labels_apart()
    test_network_paths_and_lines()
    test_resources_follow_the_sheet_and_rests()
    test_dice_attacks_and_what_to_animate()
    test_simultaneous_turns_resolve_together()
    test_players_see_only_the_branches_they_know()
    test_bags_say_what_each_one_carries()
    test_character_look_from_class_species_and_master()
    test_player_mirror_follows_master()
    test_table_code_names_and_session_key()
    test_dice_skins_load_and_reject_bad_colors()
    print('ok')
