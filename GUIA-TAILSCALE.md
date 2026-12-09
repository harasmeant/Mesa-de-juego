# Jugar a distancia con Tailscale

La app del máster hace de servidor y los jugadores se conectan a ella. Para que eso funcione por internet sin tocar el router, usad **Tailscale**: crea una red privada y cifrada entre vuestros ordenadores. Es gratis para uso personal; mira en su web cuántos usuarios entran en la cuenta gratuita.

En la misma casa (misma wifi) no hace falta: basta con la dirección local del máster (192.168.…).

## Máster (una sola vez)

1. Crea una cuenta en https://tailscale.com, instala Tailscale y entra con esa cuenta.
2. **Comparte tu ordenador con cada jugador.** En la consola de Tailscale (https://login.tailscale.com/admin/machines), en tu ordenador: menú «…» → **Share…**. Te da un enlace de invitación: mándaselo a tus jugadores. Así cada uno usa su propia cuenta de Tailscale y solo ve tu ordenador, no el resto de tu red.
   (Otra forma: invitarlos a tu red en **Users → Invite users**. Ven todos tus aparatos y cuentan como usuarios de tu cuenta.)
3. Abre la Mesa de juego, **Administrar una mesa** y tu partida. En **Partida → Jugadores…** crea a cada jugador con «Nuevo jugador…» (su nombre en esta mesa y su contraseña) y elige qué personaje lleva.
4. **Partida → Abrir a jugadores.** Sale el **código de la mesa**: comprueba que a su lado está tu dirección de Tailscale (empieza por **100.**), pulsa «Copiar» y pásaselo a tus jugadores, con la contraseña de cada uno.
5. La primera vez, **Windows** pregunta si deja a la Mesa de juego usar la red: permítelo en redes privadas. En **Linux** con cortafuegos, abre el puerto 47470 en la interfaz de Tailscale (con ufw: `sudo ufw allow in on tailscale0 to any port 47470 proto tcp`).

## Jugadores

1. Crea una cuenta en https://tailscale.com, instala Tailscale y entra.
2. Abre el enlace de invitación del máster y acéptalo: su ordenador aparece en tu Tailscale.
3. Descarga la Mesa de juego (https://github.com/harasmeant/Mesa-de-juego/releases/latest), descomprímela y abre `Mesa de juego.exe`.
4. **Unirse a una mesa → Con un código…**: pega el código del máster y pulsa «Buscar la mesa». Elige tu nombre, pon tu contraseña y deja marcado «Recordar en este ordenador»: la próxima vez entras con un clic desde «Mis mesas».

Tu copia de la partida se guarda en `Documentos/Mesa de juego/Partidas` y se pone al día sola cada vez que entras.

## Si no conecta

- **Los dos** tenéis Tailscale encendido (icono en la barra de tareas, «Connected»).
- El jugador ve el ordenador del máster en su lista de Tailscale. Si no, falta aceptar la invitación.
- El máster tiene la partida abierta y **Partida → Abrir a jugadores** marcado.
- «Contraseña incorrecta»: cuidado con las mayúsculas. «Ya está dentro desde otro ordenador»: ese nombre ya está jugando.
- «Esa mesa no está abierta ahora»: el máster tiene abierta otra partida, o el código es de otra mesa.
- «Ese código no vale»: falta un trozo o hay una errata (la O y el 0 dan igual, y los guiones también).
- Si el máster cambia de red, su dirección cambia y con ella el código: pídele el nuevo. Tu nombre y tu contraseña siguen valiendo.
- Sigue sin ir: en el ordenador del jugador, `tailscale ping 100.x.y.z` (la del máster) dice si llega. Si llega pero la Mesa no conecta, es el cortafuegos del máster (paso 5).
- El puerto es el **47470** y va dentro del código. En vez del código también vale escribir la dirección tal cual (`100.x.y.z` o `100.x.y.z:puerto`).
