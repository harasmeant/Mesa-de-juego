# Jugar a distancia con Tailscale

La app del máster hace de servidor y los jugadores se conectan a ella. Para que eso funcione por internet sin tocar el router, usad **Tailscale**: crea una red privada y cifrada entre vuestros ordenadores. Es gratis para uso personal; mira en su web cuántos usuarios entran en la cuenta gratuita.

En la misma casa (misma wifi) no hace falta: basta con la dirección local del máster (192.168.…).

## Máster (una sola vez)

1. Crea una cuenta en https://tailscale.com, instala Tailscale y entra con esa cuenta.
2. **Comparte tu ordenador con cada jugador.** En la consola de Tailscale (https://login.tailscale.com/admin/machines), en tu ordenador: menú «…» → **Share…**. Te da un enlace de invitación: mándaselo a tus jugadores. Así cada uno usa su propia cuenta de Tailscale y solo ve tu ordenador, no el resto de tu red.
   (Otra forma: invitarlos a tu red en **Users → Invite users**. Ven todos tus aparatos y cuentan como usuarios de tu cuenta.)
3. Abre la Mesa de juego con la partida y ve a **Partida → Jugadores…**: crea un usuario y una contraseña para cada jugador.
4. **Partida → Abrir a jugadores.** Sale una lista de direcciones: la tuya de Tailscale es la que empieza por **100.** Pásasela a los jugadores con su usuario y su contraseña.
5. La primera vez, **Windows** pregunta si deja a la Mesa de juego usar la red: permítelo en redes privadas. En **Linux** con cortafuegos, abre el puerto 47470 en la interfaz de Tailscale (con ufw: `sudo ufw allow in on tailscale0 to any port 47470 proto tcp`).

## Jugadores

1. Crea una cuenta en https://tailscale.com, instala Tailscale y entra.
2. Abre el enlace de invitación del máster y acéptalo: su ordenador aparece en tu Tailscale.
3. Descarga la Mesa de juego (https://github.com/harasmeant/Mesa-de-juego/releases/latest), descomprímela y abre `Mesa de juego.exe`.
4. **Partida → Unirse a una partida**: escribe la dirección del máster (100.x.y.z), tu usuario y tu contraseña.

Tu copia de la partida se guarda en `Documentos/Mesa de juego/Partidas` y se pone al día sola cada vez que entras.

## Si no conecta

- **Los dos** tenéis Tailscale encendido (icono en la barra de tareas, «Connected»).
- El jugador ve el ordenador del máster en su lista de Tailscale. Si no, falta aceptar la invitación.
- El máster tiene la partida abierta y **Partida → Abrir a jugadores** marcado.
- «Usuario o contraseña incorrectos»: cuidado con las mayúsculas. También sale si ese usuario ya está conectado en otro sitio.
- Sigue sin ir: en el ordenador del jugador, `tailscale ping 100.x.y.z` (la del máster) dice si llega. Si llega pero la Mesa no conecta, es el cortafuegos del máster (paso 5).
- El puerto es el **47470**. Si el máster usa otro, se escribe `100.x.y.z:puerto`.
