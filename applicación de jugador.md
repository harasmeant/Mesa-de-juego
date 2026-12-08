# Aplicación de jugador

Los jugadores tienen su propia app, conectada a la del máster, en vez de ver el proyector por Discord o Meet. Ven el mapa tal como lo pone el máster, cada uno tiene una copia del `.mesa` que se pone al día sola y desde ella mandan acciones (atacar, tirar dados) que el máster acepta o rechaza, como en Roll20. Para el máster todo sigue igual.

## Decisiones

- **Conexión**: la app del máster hace de servidor. Para jugar a distancia, todos usan **Tailscale** (o ZeroTier), que es gratis y no obliga a tocar el router; el jugador escribe la IP de Tailscale del máster y la clave de la partida. En la misma wifi vale la IP local. No hay servidor en la nube.
- **Dados**: los tira el ordenador del máster cuando el jugador pulsa el botón, así nadie puede trucarlos, y todos ven el resultado. El máster acepta o rechaza el ataque y decide el daño.
- **Qué ven los jugadores**: la escena proyectada y el tablero (los personajes con la casilla del Reparto). Las fichas enteras y las notas, solo si el máster pulsa «Mostrar a los jugadores». Cada jugador ve siempre su propia ficha.
- **Pantalla del jugador**: está hecha como la mesa de personajes del máster, en tres columnas:
  - **Izquierda, notas**: las notas propias del jugador, que puede escribir y enlazar con `[[...]]` igual que el máster, y debajo las que el máster le ha mostrado (solo lectura). Sus notas se guardan en `mis-notas/` de su copia; la sincronización no las toca y el máster no las ve.
  - **Centro, el mapa entero**: la escena y el tablero con todos los personajes visibles, en vivo y con las animaciones.
  - **Derecha, su ficha**: la ficha completa como la ve el máster. Arriba, unos contadores que el jugador maneja: PG, maná o espacios de conjuro, dados de golpe, usos de habilidades, inspiración y estados. Debajo, los botones «Descanso corto» y «Descanso largo», que rellenan lo que toque y piden al máster que lo confirme.
- **Recursos de la ficha**: se escriben en la plantilla del personaje con una línea como `- Maná: 12/12 (largo)` o `- Ki: 3/3 (corto)`, donde lo que va entre paréntesis dice qué descanso lo recupera. Así cada sistema de juego o mod pone los suyos. Lo que se gasta va al `estado` del `proyecto.json` del máster, igual que los PG. Cuando el jugador cambia un contador, envía `{recurso: {nombre, valor}}`; el máster lo aplica y lo reenvía, y así el máster también lo ve en su tarjeta.
- **Cuentas**: cada partida tiene contraseña de máster y una cuenta (usuario y contraseña) por jugador, guardadas cifradas en el `.mesa` del máster. Un jugador entra con su cuenta y solo recibe lo que el máster deja ver, así que aunque abra su espejo con la app como máster no hay nada más dentro.
- **Quién ve qué**: el máster decide por cada cosa (escena, ficha o nota) si la ve todo el mundo o solo ciertos jugadores. Cada jugador recibe su propia vista. Hecho en la fase 2: botón «Jugadores» en la ficha y «Mostrar» en las notas.
- **El `.mesa` del máster manda.** La copia del jugador es un espejo: contiene solo lo que el máster deja ver y no se edita. Nada de lo que envía un jugador se escribe como archivo en el `.mesa` del máster.

- **Animaciones**: lo que hace el máster no aparece de golpe en las pantallas de los jugadores, sino con una animación. Al cambiar de escena hay un fundido. Los PG suben o bajan contando y la tarjeta parpadea en rojo con el daño o en verde con la curación. Un estado nuevo entra con un pequeño salto. El ataque se ve como una flecha que va del atacante al objetivo. Al pasar turno, el halo pasa de una tarjeta a otra. Una ficha o nota recién mostrada se despliega.
- **Dados en la mesa**: cuando alguien tira, sale un dado de su tarjeta que va botando por el tablero, cambia de cara mientras rueda y se para enseñando el resultado (en grande si es 20 natural o 1). El número lo decide el máster con `random` antes de la animación, y todos ven ese mismo número. La animación es solo decorado: no hace falta física de verdad.

## Cómo funciona

```
Máster (mesa.py)  ── QTcpServer, puerto 47470 ──►  Jugador (mesa.py --jugador)
   proyecto.json completo                             Nombre.mesa (espejo filtrado)
   filtra lo visible  ── vista + archivos ──►         pinta escena + tablero
   cola de peticiones ◄── ataque / tirada ──          botones Atacar, Dados
```

- **Red**: `QtNetwork`, que ya viene con PySide6, así que no hace falta instalar nada más. Cada mensaje es una línea JSON.
- **Al conectarse**: el jugador manda `{hola, nombre, clave, manifiesto}`, donde el manifiesto es `{ruta: sha256}` de lo que ya tiene en su copia. El máster responde con la *vista* (un `proyecto.json` recortado a lo visible) y solo los archivos que faltan o han cambiado. Si el jugador traía una copia antigua, aquí se pone al día; si se ha ocultado algo, se borra de su copia.
- **En vivo**: cuando el máster cambia de escena, toca PG o estados, mueve una tarjeta, pasa turno o muestra una ficha, se envía la vista nueva (unos pocos KB, agrupando los cambios cada ~200 ms) y los archivos nuevos que hagan falta.
- **Peticiones del jugador**: `{ataque: {de, a, modificador}}` o `{tirada: "1d20+3"}`. El máster tira con el `roll()` que ya existe y lo envía a todos. Un ataque aparece en la columna Combate con «Aceptar / Rechazar». Si lo acepta, sigue el `attack()` de ahora (pide el daño, lo resta y lo apunta en el registro).

## Cambios en el código

- **`red.py` (nuevo)**: servidor y cliente, más dos funciones sin Qt que llevan pruebas: `vista(proyecto, jugador)`, que filtra, y `diferencias(manifiesto_máster, manifiesto_jugador)`.
- **`mesa.py`**:
  - `Project`: un campo `visible` en el estado de cada personaje, `notas_visibles` en `proyecto.json` y `jugador` (quién lleva cada ficha).
  - Máster: menú «Partida → Abrir a jugadores…» (puerto y clave), lista de conectados, la casilla «Mostrar a los jugadores» en la ficha y en la nota, y los botones Aceptar/Rechazar en Combate.
  - Jugador: `--jugador` abre la vista de tres columnas. Reutiliza el panel de notas y su mapa (`NoteMap`), `Stage` y `Board` (el tablero, sin arrastrar ni editar), y el visor de fichas. Añade los contadores de recursos, el registro de combate y los botones Atacar (el objetivo se elige en el tablero) y Dados.
  - Una función `recursos(texto)` que lee las líneas `- Maná: 12/12 (largo)` de la ficha, con su prueba.
- **Animaciones**: con `QVariantAnimation` y `QPropertyAnimation`, que ya trae Qt, sin librerías nuevas. Una capa transparente sobre el `Board` (como el `Overlay` de las flechas) pinta los dados y los números que saltan. El dado hace un rebote calculado a mano (parábolas que pierden altura) en ~1,2 s. El jugador anima comparando la vista nueva con la anterior, así el máster no tiene que enviar nada más. Las tiradas llegan como evento `{dado: {quien, caras, resultado}}`. El máster también ve las animaciones en su mesa y en el proyector.
- **Windows**: el mismo `.exe`. Al abrirlo pregunta «Máster / Jugador», o se usa un acceso directo con `--jugador`.

## Fases

1. **Espejo** ✅: conectar con usuario y contraseña, sincronizar la copia y ver la escena y el tablero en vivo (solo mirar).
2. **La pantalla del jugador** ✅: tres columnas (notas, mapa y su ficha), sus notas propias, los recursos con sus contadores, los descansos corto y largo, y «Mostrar a los jugadores» en fichas y notas.
3. **Acciones y animaciones** ✅: Atacar con tirada a la vista, Aceptar/Rechazar del máster, tiradas libres, el dado que bota desde la tarjeta, las animaciones de PG, estados, flechas y turno, y el aviso de «te toca».
4. **Más adelante**: mover la propia ficha en el mapa, editar la propia ficha (el máster aprueba), chat y el visor de mapas cuando esté hecho, que se enviaría igual que las escenas.

## Seguridad

- Clave de partida obligatoria. Tailscale cifra la conexión.
- El jugador comprueba toda ruta que le llega (nada de `..` ni rutas absolutas) y solo escribe dentro de su espejo.
- El máster no ejecuta ni guarda nada de lo que le mandan: solo acepta peticiones con forma conocida y con un personaje que exista. Un jugador solo puede cambiar los recursos de su propio personaje, y nunca por encima del máximo.
