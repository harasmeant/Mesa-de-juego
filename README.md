# Mesa de juego

Panel del máster: escenas (fondos para el proyector, como diapositivas), parámetros de música para la IA y fichas de personaje.

```bash
python3 mesa.py                         # requiere PySide6; reabre la última sesión
python3 mesa.py proyectos/Sesion.mesa   # abre un proyecto
python3 mesa.py "ejemplos/La Marea Hueca.mesa"   # campaña de prueba con personajes, relaciones y vida
python3 test_mesa.py                    # pruebas
```

- Cada sesión es una carpeta `proyectos/Nombre.mesa/` (`proyecto.json`, `imagenes/`, `personajes/`). Se guarda sola.
- Personajes: «Nueva ficha…» crea una desde una plantilla de `recursos/plantillas/` (jugador 5e, PNJ o monstruo, libre) y «Editar» la cambia en la propia app. Para un tipo de ficha propio, añade otro `.md` a esa carpeta; `{nombre}` se sustituye por el nombre.
- Reparto (panel de la izquierda): todos los personajes como tarjetas; la casilla decide quién entra en la mesa de personajes, que se redibuja al momento.
- Mesa de personajes (panel de abajo): las fichas marcadas en el Reparto, con PG, temporales y estados en vivo (se guardan en `proyecto.json`). En la caja de PG, `-5` es daño (gasta antes los temporales) y `3` es curación. Las tarjetas se arrastran. «Iniciativa» saca un escudo en cada tarjeta para escribirla. Las relaciones salen de los enlaces de cada ficha (`- Hermana de [Tobin](<Tobin Lanzagris.md>)`) y se dibujan con las ramas de PrOSperus; sin PrOSperus, con una curva simple.
- Combate: con la iniciativa de todos puesta sale «Iniciar combate». El que tiene el turno se ve más grande y con halo. Herramientas: ⚔ Atacar (arrastra hasta el objetivo; pide el daño y lo resta), 🛡 Defender (hasta su siguiente turno) y ✎ Describir acción. Todo queda en el panel Combate y en `combates/` dentro de la sesión.
- Orden de turnos justo: tablas de reparto justo de Stand-up Maths para 2 a 24 personas (`recursos/turnos-justos.json`; con 2 es ABBA BAAB). A = la iniciativa más alta; cada fila son dos rondas. Con más de 24 se alterna ronda a ronda.
- F5 proyecta en la pantalla elegida; ←/→ o AvPág/RePág pasan escena (sirve un mando de presentaciones).
- Con PrOSperus en marcha usa su paleta, su filigrana y su fondo; si no, los suyos copiados en `recursos/` (`tema.json`, `fondo.jpg`, ramas en `ramas.py` y marco en `marco.py`).

## Windows

GitHub la construye en una máquina Windows (`.github/workflows/windows.yml`): en la pestaña **Actions → Windows → Run workflow** sale un zip descargable; con una etiqueta (`git tag v0.1 && git push --tags`) se publica además como release. Se descomprime y se abre `Mesa de juego.exe`. La primera vez copia la campaña de ejemplo a `Documentos/Mesa de juego/` y la abre.
