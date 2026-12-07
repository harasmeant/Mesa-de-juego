"""Pruebas: python3 -m pytest -q  (o python3 test_mesa.py)."""
import tempfile
from pathlib import Path

from mesa import DEFAULT_PARAMS, Project, build_prompt, new_scene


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


if __name__ == '__main__':
    test_prompt_follows_sliders()
    test_project_roundtrip_and_unique_imports()
    print('ok')
