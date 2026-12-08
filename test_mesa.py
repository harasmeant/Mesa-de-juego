"""Pruebas: python3 -m pytest -q  (o python3 test_mesa.py)."""
import tempfile
from pathlib import Path

from mesa import DEFAULT_PARAMS, TEMPLATES, Combat, Project, apply_hp, armor, build_prompt, new_scene, relations, summary, turn_order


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
    print('ok')
