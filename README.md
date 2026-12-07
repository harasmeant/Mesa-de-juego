# Mesa de juego

Panel del máster: escenas (fondos para el proyector, como diapositivas), parámetros de música para la IA y fichas de personaje.

```bash
python3 mesa.py                         # requiere PySide6
python3 mesa.py proyectos/Sesion.mesa   # abre un proyecto
python3 test_mesa.py                    # pruebas
```

- Cada sesión es una carpeta `proyectos/Nombre.mesa/` (`proyecto.json`, `imagenes/`, `personajes/`). Se guarda sola.
- F5 proyecta en la pantalla elegida; ←/→ o AvPág/RePág pasan escena (sirve un mando de presentaciones).
- Con PrOSperus en marcha usa su paleta, su filigrana y su fondo; si no, `recursos/fondo.png`.
