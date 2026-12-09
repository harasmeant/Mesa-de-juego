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
- Ventana principal: a la izquierda Escenas y Música (pestañas), en el centro lo que sale en el proyector y a la derecha los personajes en ficha reducida (vida, CA, estados); un clic despliega la ficha entera debajo, con «Editar», y otro la pliega.
- **Personalidad de cada personaje**: la ficha se ve como un pergamino, con su retrato, el nombre, los atributos en escudos y un remate de ramas. Cada personaje tiene su color, que tiñe su tarjeta, los títulos de su ficha y las ramas de sus relaciones. Por defecto sale de su clase o del tipo de criatura (guerrera en rojo, bruja en morado, pícaro en verde gris…), y la clase y la especie eligen los adornos de sus ramas (rombos y grecas para la guerrera, plumas para el pícaro, hojas si es elfo…). Debajo de la ficha, «Retrato…» y «Color…» los cambian. Los jugadores lo ven igual.
- Notas (bajo la vista previa): a lo PrOSperus, cada nota es un `.md` en `notas/` de la sesión. `[[Otra nota]]` enlaza (si no existe, se crea al pulsarla) y `[[Corvin Hale]]` abre la ficha de ese personaje. «Mapa» dibuja las notas y sus enlaces con las ramas; **F7** lo abre en grande, con un trozo de cada nota. Las notas se arrastran y recuerdan su sitio (los dos mapas lo comparten) y `[[Nota|texto]]` pone ese texto en la rama. Al lado, Dados (d4–d100, cantidad y modificador) y Tablas aleatorias.
- **Bolsas** (mochilas, bolsas de contención, un armario…): F7 → «Nueva bolsa…». Es una nota con `- Está en: [[Brenna Lanzagris]]` (un personaje, otra bolsa o un sitio) y una sección `## Dentro` con un objeto por línea (`- [[Espada larga]]`). En el mapa de notas salen con borde dorado y asa; lo que está en una bolsa que nadie lleva encima (un armario, un cofre) sale con línea discontinua: no está a mano. La ficha de cada personaje acaba con sus bolsas y lo que hay dentro, y avisa de los objetos de su ficha que se dejó en otro sitio. El jugador ve las bolsas que lleva su personaje. Sacar algo de una bolsa o dejarlo en el armario es mover su línea de una nota a otra.
- Mesa de personajes (F6 o el botón del centro): ventana a pantalla completa en la pantalla del máster; Esc o F6 para volver. A la izquierda el Reparto (la casilla decide quién sale en el mapa); a la derecha el mapa con PG, temporales y estados en vivo (se guardan en `proyecto.json`; en la caja de PG, `-5` es daño y `3` curación). Las tarjetas se arrastran. «Iniciativa» saca un escudo en cada tarjeta para escribirla. Las relaciones salen de los enlaces de cada ficha (`- Hermana de [Tobin](<Tobin Lanzagris.md>)`) y se dibujan con las ramas de PrOSperus. Pulsar un nombre abre su ficha encima.
- Combate: con la iniciativa de todos puesta sale «Iniciar combate». El que tiene el turno se ve más grande y con halo. Herramientas: ⚔ Atacar (arrastra hasta el objetivo; pide el daño y lo resta), Defender (hasta su siguiente turno) y ✎ Describir acción. Todo queda en la columna Combate de la mesa de personajes y en `combates/` dentro de la sesión.
- Orden de turnos justo: tablas de reparto justo de Stand-up Maths para 2 a 24 personas (`recursos/turnos-justos.json`; con 2 es ABBA BAAB). A = la iniciativa más alta; cada fila son dos rondas. Con más de 24 se alterna ronda a ronda.
- F5 proyecta en la pantalla elegida (o, eligiendo «Ventana para compartir», en una ventana normal de 1280×720 que Discord, Meet u OBS capturan por su título, «Mesa de juego · proyector»); ←/→ o AvPág/RePág pasan escena (sirve un mando de presentaciones).
- **Modo mesa** (F8, en Ver): para jugar con el proyector apuntando a la mesa y sin segunda pantalla. La ventana del máster pasa a pantalla completa en la pantalla elegida (la del proyector, o la tuya si solo hay una), de borde a borde y sin paneles: la escena o la mesa de personajes, que es lo que cae sobre la mesa. Arriba sale una barra al acercar el ratón al borde o al tocar ☰ (escena anterior y siguiente, escena o mesa de personajes, dados, salir) y se esconde sola a los 4 segundos. Las fichas, las notas y el mapa de notas no se abren en este modo, porque se verían proyectados. Esc sale.
- Con PrOSperus en marcha usa su paleta, su filigrana y su fondo; si no, los suyos copiados en `recursos/` (`tema.json`, `fondo.jpg`, ramas en `ramas.py` y marco en `marco.py`).

## Jugar en red (app del jugador)

Cada jugador tiene la app y ve en vivo, en su ordenador, la escena y la mesa de personajes del máster, y desde ella tira dados, ataca y gasta sus recursos.

Al abrir la app sale la **pantalla de inicio** con dos puertas: **Administrar una mesa** (eres el máster: tus partidas de este ordenador, «Abrir otra…» y «Nueva…»; si la mesa tiene contraseña de máster, la pide) y **Unirse a una mesa** (eres jugador: «Con un código…» y la lista de «Mis mesas» para volver con un clic).

![Cómo se juega en red: el máster filtra la partida y cada jugador recibe por Tailscale solo lo que se le enseña](docs/diagrama-red.png)

- **Máster**: Partida → Jugadores… enseña el **código de la mesa** (`MESA-XXXXXX-XXXXXX-XXXXXX`, con «Copiar») y una fila por jugador: su nombre en esta mesa, el personaje que lleva, «Contraseña…» y «Quitar». Partida → Abrir a jugadores abre la mesa. Partida → Contraseña de máster protege la partida al administrarla.
- **Código**: lleva la dirección del máster (elige la de Tailscale, que empieza por `100.`, para jugar a distancia; en la misma wifi vale la de casa), el puerto 47470 y qué mesa es. No es secreto: sin el nombre y la contraseña no se entra. Si el máster tiene abierta otra partida, el jugador lo sabe en vez de entrar en la que no es.
- **Jugador**: «Unirse a una mesa» → pone el código, elige su nombre de la lista de jugadores de esa mesa y pone su contraseña. Con «Recordar en este ordenador» el máster le da una llave (no se guarda la contraseña) y la próxima vez basta un clic en «Mis mesas». Si el máster le cambia la contraseña o le quita la cuenta, la llave deja de valer. También `python3 mesa.py --jugador`. A distancia, con [Tailscale](https://tailscale.com): paso a paso en la [guía de Tailscale](GUIA-TAILSCALE.md), también en Ayuda → Cómo jugar a distancia.
- **Qué ve cada jugador**: la escena y la mesa de personajes; en la ficha de un personaje, el botón **Jugadores** dice quién lo lleva (ese jugador ve siempre su ficha) y quién más ve la ficha entera; en las notas, **Mostrar** dice a quién se enseña cada una («Todos» o jugadores sueltos).
- **Ramas (relaciones)**: un jugador ve las ramas de su ficha y de las fichas que le enseñas. Para enseñar una relación suelta sin enseñar la ficha, usa el botón Jugadores de la ficha → «Ramas que ven aparte».
- **Pantalla del jugador**: a la izquierda sus notas (en `mis-notas/`, el máster no las ve) y las que el máster le enseña; en el centro el mapa en vivo; a la derecha su ficha con los recursos y los botones de descanso corto y largo (el máster los permite o no).
- **Recursos**: en la ficha, una sección `## Recursos` con líneas `- Maná: 12/12 (largo)` o `- Ki: 3/3 (corto)`; el paréntesis dice qué descanso lo recupera (el largo recupera todo y los PG). El jugador los gasta con −/+ y el máster los ve en la tarjeta.
- **Dados y ataques**: el jugador tira dados o pulsa ⚔ Atacar (objetivo de la mesa y arma de la tabla de ataques de su ficha). Tira el ordenador del máster, así que nadie puede trucarlo, y en todas las mesas sale el dado botando desde la tarjeta de quien tira. El ataque le llega al máster con el resultado y el daño ya tirado, y él decide si golpea con Aceptar o Rechazar.
- **Qué se ve de cada ataque**: la flecha de ataque es una rama roja (el mismo generador que las relaciones) con punta de fantasía, y lleva escrito el arma, el daño y su tipo («Espada larga · 7 cortante»), que salen de la tabla de ataques de la ficha. A todos les llega además el aviso «Brenna golpea a Ysmerath con Espada larga: 7 de daño cortante».
- **Turnos simultáneos**: pulsa «Simultáneo» antes de «Iniciar combate». Cada uno prepara su acción en secreto: el jugador con «Preparar ataque…» u «Otra acción…», y el máster, para sus PNJ, con «Preparar acción…». En la tarjeta de quien ya ha preparado la suya sale «✔ Listo». Cuando están todos, o cuando el máster pulsa «Resolver ahora», se tiran todos los dados a la vez y el máster acepta o rechaza cada ataque.
- **Animaciones**: lo que hace el máster sale animado en las pantallas de los jugadores. El daño y la curación salen como un número que sube con un destello rojo o verde, y los estados como un aviso que sube. Las flechas de ataque crecen hasta su objetivo. Al cambiar de turno sale «Turno de…», o «¡Te toca!» si es el tuyo. La escena cambia con un fundido.
- El jugador guarda un espejo en `Partidas/<partida>.mesa` con solo lo que el máster deja ver; al entrar se pone al día (lo nuevo llega, lo que el máster quitó se borra). Las cuentas y la contraseña de máster nunca salen del ordenador del máster.

## Mods (tablas y plantillas de la comunidad)

Un mod es una carpeta con `tablas/` y/o `plantillas/`, todo en `.md`: solo datos, nunca código, así que instalar uno compartido no puede hacer daño. Para instalarlo, cópialo en la carpeta de mods (Archivo → Abrir carpeta de mods; en Windows, `Documentos/Mesa de juego/mods`) y pulsa ↻.

- **Tabla**: cada línea `- …` es una entrada. `{Otra tabla}` mete una entrada al azar de esa tabla y `{2d6+1}` una tirada. Ejemplo: `- {Nombre} {Apellido}, {Oficio}; {Rasgo}.`
- **Plantilla de ficha**: como las de `recursos/plantillas/`; `{nombre}` se cambia por el nombre del personaje.

El mod de serie está en `recursos/mods/Básico/` (nombres, PNJ al vuelo, rumores, botín, clima, tabernas): cópialo y cámbialo para empezar el tuyo.

## Windows

GitHub la construye en una máquina Windows (`.github/workflows/windows.yml`): en la pestaña **Actions → Windows → Run workflow** sale un zip descargable; con una etiqueta (`git tag v0.1 && git push --tags`) se publica además como release. Se descomprime y se abre `Mesa de juego.exe`. La primera vez copia la campaña de ejemplo a `Documentos/Mesa de juego/` y la abre.

## Licencia

Código abierto con licencia [Apache 2.0](LICENSE): puedes usarla, cambiarla y repartirla, también en proyectos de pago, pero tienes que **mencionar el proyecto original** («Mesa de juego, de harasmeant», con su enlace), incluir los archivos [LICENSE](LICENSE) y [NOTICE](NOTICE), y señalar qué archivos has cambiado. Las piezas de terceros (Qt/PySide6, con licencia LGPL v3) están en [TERCEROS.md](TERCEROS.md).
