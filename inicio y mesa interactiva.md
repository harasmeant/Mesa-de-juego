# Inicio, códigos y mesa interactiva

La app tiene dos puertas: **Administrar una mesa** (eres el máster, en tu ordenador) y **Unirse a una mesa** (eres jugador, con un código). Al unirte se activa lo que el jugador puede hacer: escribir y usar el mapa.

## Decisiones

- **Pantalla de inicio**: siempre al abrir la app. Dos botones grandes, «Administrar una mesa» y «Unirse a una mesa», con las recientes de cada uno debajo (un clic y entras).
- **Código + contraseña**: el código dice *a qué mesa* te conectas; tu nombre en esa mesa y su contraseña dicen *quién eres*.
- **Mapa interactivo**: los personajes tienen ficha sobre la escena, cada jugador mueve la suya (y su tarjeta en la mesa de personajes), puede marcar un punto, dibujar y medir.
- **Escritura**: su ficha (el máster aprueba cada cambio), un chat de mesa y notas compartidas que el máster deja editar.

## Administrar una mesa

- Lista de las mesas de `Documentos/Mesa de juego`, más «Abrir otra…» y «Nueva…».
- Si la mesa tiene contraseña de máster, la pide (como ahora). Abre la app del máster tal cual.
- **Partida → Jugadores…** pasa a ser una ventana de verdad: una fila por jugador con usuario, personaje que lleva, contraseña («Cambiar…») y «Quitar». Arriba, el **código de la mesa** con «Copiar».

## Código de la mesa

- Ejemplo: `MESA-K7Q2-9XPD-M3TA`. Lleva la dirección del máster (la de Tailscale si la hay, si no la de casa), el puerto y un identificador de la mesa, más una letra de control para pillar erratas. Se escribe sin distinguir mayúsculas y los guiones dan igual.
- Uno por mesa: el máster se lo pasa a todos. Sin contraseña no sirve de nada.
- El identificador asegura que entras en la mesa buena: si el máster tiene abierta otra partida, el servidor lo dice en vez de meterte en la que no es.
- Si cambia la dirección del máster (otro wifi), se genera otro código; las cuentas siguen igual.

## Unirse a una mesa

- Las cuentas son **de cada mesa**: en una mesa eres «Hermano», en otra puedes ser otro nombre. Cada jugador de la mesa tiene su nombre y su contraseña, que crea el máster.
- La primera vez: pones el código, la app se conecta y te enseña los nombres de los jugadores de esa mesa; eliges el tuyo y pones tu contraseña. Casilla «Recordar en este ordenador».
- Recordar no guarda la contraseña: el máster da al entrar una **llave de sesión** (aleatoria) que se guarda en el ordenador del jugador. La próxima vez basta con pulsar la mesa en «Mis mesas». Si el máster quita la cuenta o le cambia la contraseña, la llave deja de valer.
- Si el máster no está conectado, sale «La mesa no está abierta» y no se pierde nada: el espejo de la última vez se puede mirar sin conexión (solo leer).

## Mapa interactivo

- **Fichas sobre la escena**: cada personaje de la mesa tiene una ficha redonda con su retrato y su color encima de la imagen de la escena. Su sitio se guarda por escena (en fracción del tamaño, como el mapa de notas), así sale igual en el proyector, en el máster y en cada jugador. El máster las mueve todas; el jugador, solo la suya.
- **Mover su ficha**: arrastrar la propia ficha en la escena o la propia tarjeta en la mesa de personajes. Va al máster, que lo aplica y lo reparte (sin preguntar: es solo moverse). El máster puede bloquear el movimiento (por ejemplo en combate por turnos: solo se mueve quien tiene el turno).
- **Marcar un punto**: un clic en la escena deja un círculo con su color que late unos segundos en todas las pantallas, con su nombre. No se guarda.
- **Dibujar**: trazos a mano sobre la escena, con su color. Se guardan con la escena; cada uno borra los suyos y el máster todos («Borrar dibujos»).
- **Medir**: una regla del punto A al B. Necesita la escala de la escena: el máster dice cuánto mide algo (por ejemplo, «el ancho de la imagen son 30 m» o el tamaño de una casilla). Mientras mides, los demás ven la regla.

## Escritura

- **Su ficha, con aprobación**: el jugador pulsa «Editar» en su ficha y, al terminar, «Proponer cambios». Al máster le sale lo que cambia (líneas quitadas y añadidas) con Aceptar / Rechazar. Si lo acepta, se escribe y les llega a todos los que la ven.
- **Chat de mesa**: debajo del registro, mensajes a todos o «solo al máster». El máster puede escribir a todos o a uno. Se guarda en `chat/` de la partida, por sesión.
- **Notas compartidas**: en el menú «Mostrar» de una nota, además de quién la ve, quién la **escribe**. El jugador la edita en su app; el cambio va al máster, se guarda y llega a los demás. Si dos la escriben a la vez gana el último (aviso en pantalla).

## Fases

1. **Inicio y códigos** ✅: pantalla de inicio, Administrar (lista local y contraseña), ventana de Jugadores, código de mesa, Unirse con código + contraseña, llave de sesión y «Mis mesas».
2. **Fichas en la escena**: fichas con retrato sobre la escena (máster, proyector y jugadores), mover la suya, mover su tarjeta, marcar un punto, bloqueo de movimiento.
3. **Dibujar y medir**: trazos por escena, borrar, escala de la escena y regla compartida.
4. **Escritura**: chat, ficha con aprobación y notas compartidas.

## Seguridad

- El código no es secreto: solo dice dónde está la mesa. Lo que abre la puerta es usuario y contraseña (o la llave de sesión), que el máster guarda cifradas como ahora.
- Todo lo que manda un jugador lo comprueba el máster: solo su ficha, sus trazos y las notas que le deja escribir; tamaños máximos; nada fuera de la carpeta.
- **La contraseña no viaja nunca**: el máster manda un reto aleatorio y el jugador responde con una prueba hecha con su contraseña (HMAC del reto con su PBKDF2). Sirve una sola vez, así que quien escuche la red no puede ni leerla ni repetirla. Con la llave de «recordar» pasa igual, y la llave tampoco viaja: la calculan los dos lados al entrar.
- Contraseñas guardadas con PBKDF2-SHA256 de 600 000 vueltas y sal aleatoria (las de antes, de 200 000, siguen valiendo; al cambiarlas pasan a 600 000).
- Tras 5 fallos seguidos con un nombre, un minuto sin poder probar.
- Lo que no cubre: sin Tailscale, el resto de la partida (vista, archivos, tiradas) va sin cifrar por la red de casa; la carpeta .mesa del máster está en claro en su disco (la contraseña de máster solo impide abrirla con la app); y quien tenga el .mesa del máster podría entrar como cualquier jugador.
- Tailscale cifra la conexión.
