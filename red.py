"""Red de la mesa: la app del máster sirve su partida y cada jugador guarda un espejo de lo que el máster deja ver.

Un mensaje JSON por línea. El .mesa del máster manda: el espejo del jugador es un .mesa normal (se abre con
Project) con solo lo visible, y nada de lo que manda un jugador se escribe en el del máster.
Cada jugador entra con su usuario y contraseña (las cuentas las crea el máster en su .mesa).
Conversación: jugador «hola» (usuario, clave) → máster «partida» (nombre) → jugador «tengo» ({ruta: sha256} de su
espejo) → máster los «archivo» que le faltan o han cambiado, «borra» lo que ya no puede ver, y la «vista»; luego, una «vista» nueva en cada cambio."""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath

from PySide6.QtNetwork import QAbstractSocket, QHostAddress, QNetworkInterface, QTcpServer, QTcpSocket

PUERTO = 47470
CARPETAS = ('imagenes', 'personajes', 'notas')  # lo único que un espejo recibe como archivo
MAX_JUGADOR = 1 << 20   # lo que manda un jugador es pequeño
MAX_MASTER = 96 << 20   # una imagen en base64


def segura(rel):
    """Ruta relativa dentro de imagenes/ o personajes/, sin salir de la carpeta (ni .., ni absoluta, ni C:)."""
    if not isinstance(rel, str) or '\\' in rel or ':' in rel:
        return False
    parts = PurePosixPath(rel).parts
    return len(parts) >= 2 and parts[0] in CARPETAS and '..' not in parts and not rel.startswith('/')


def cifra(clave, sal=None):
    """Contraseña guardada como «sal$pbkdf2»: en el .mesa nunca va la contraseña tal cual."""
    sal = sal or os.urandom(16).hex()
    return sal + '$' + hashlib.pbkdf2_hmac('sha256', clave.encode(), bytes.fromhex(sal), 200_000).hex()


def comprueba(clave, guardada):
    if not isinstance(clave, str) or not isinstance(guardada, str) or '$' not in guardada:
        return False
    try:
        return hmac.compare_digest(cifra(clave, guardada.split('$')[0]), guardada)
    except ValueError:  # sal que no es hexadecimal
        return False


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def manifiesto(carpeta):
    """{ruta: sha256} de los archivos de un espejo."""
    carpeta = Path(carpeta)
    return {p.relative_to(carpeta).as_posix(): sha(p)
            for sub in CARPETAS if (carpeta / sub).is_dir() for p in sorted((carpeta / sub).rglob('*')) if p.is_file()}


def sees(who, user):
    """Lista de quién ve algo: '*' es todo el mundo."""
    return '*' in who or user in who


def vista(project, escena, turno, iniciativa, usuario, flechas=(), listos=(), simultaneo=False, ramas=(), bolsas={}, aspecto={}):
    """Lo que ve un jugador: la escena proyectada, la mesa de personajes (los marcados en el Reparto), su personaje,
    y las fichas y notas que el máster le enseña, más las bolsas que lleva su personaje ({nota: ficha de quien la lleva}).
    Nada de quién ve qué: eso es del máster."""
    state = project.char_state
    rels = [rel for rel in project.characters if state(rel)['mesa']]
    mine = next((rel for rel in project.characters if state(rel)['jugador'] == usuario), None)
    sheets = [rel for rel in project.characters if (rel == mine or sees(state(rel)['ven'], usuario))
              and rel.lower().endswith('.md')]
    return {'escena': escena if segura(escena) else '', 'personajes': rels,
            'estado': {rel: {k: v for k, v in state(rel).items() if k != 'ven'} for rel in rels + [mine] if rel},
            'turno': turno if turno in rels else None, 'iniciativa': bool(iniciativa), 'mio': mine,
            'flechas': [[a, t, label] for a, t, label in flechas if a in rels and t in rels],
            'listos': [rel for rel in listos if rel in rels], 'simultaneo': bool(simultaneo),
            # Relaciones entre los de la mesa: las de las fichas que ve, y las que el máster enseña sueltas.
            'ramas': [[src, dst, label] for src, dst, label in ramas if src in rels and dst in rels
                      and (src in sheets or sees(project.link_view.get(f'{src}>{dst}', []), usuario))],
            'aspecto': {rel: aspecto[rel] for rel in rels + [mine] if rel in aspecto},  # color, adornos y retrato
            'fichas': sheets, 'notas': sorted({f"notas/{name.replace('/', '-')}.md" for name, who in project.note_view.items()
                                               if sees(who, usuario)} | {note for note, rel in bolsas.items() if rel == mine})}


def espejo(v):
    """proyecto.json del espejo: un .mesa que Project abre (escena y personajes), más la vista tal cual."""
    return {'version': 1, 'escenas': [{'image': v['escena']}] if v['escena'] else [],
            'personajes': v['personajes'], 'estado': v['estado'], 'vista': v}


def lineas(buf, datos, maximo):
    """Añade datos al bytearray buf y devuelve los mensajes completos. ValueError si llega basura."""
    buf.extend(datos)
    end = buf.rfind(b'\n')
    if end < 0:
        if len(buf) > maximo:
            raise ValueError('mensaje demasiado largo')
        return []
    completas = bytes(buf[:end]).split(b'\n')
    del buf[:end + 1]
    if len(buf) > maximo or any(len(x) > maximo for x in completas):
        raise ValueError('mensaje demasiado largo')
    mensajes = [json.loads(x) for x in completas if x.strip()]
    if not all(isinstance(m, dict) for m in mensajes):
        raise ValueError('mensaje sin forma')
    return mensajes


def envia(socket, mensaje):
    socket.write(json.dumps(mensaje, ensure_ascii=False).encode() + b'\n')


def escribe(path, datos):
    """Atómico, como write_atomic: un corte no deja el archivo a medias."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_bytes(datos)
    tmp.replace(path)


def direcciones():
    """IPv4 de este ordenador que no son la de sí mismo (la de Tailscale empieza por 100.)."""
    return [a.toString() for a in QNetworkInterface.allAddresses()
            if a.protocol() == QAbstractSocket.NetworkLayerProtocol.IPv4Protocol and not a.isLoopback()]


class Servidor:
    """En la app del máster. publicar() con cada cambio; avisar(texto) cuenta quién entra y sale y
    pedir(usuario, mensaje) recibe lo que piden los jugadores (recurso, descanso).
    vista_de(usuario): lo que ve ese jugador; cuentas: {usuario: contraseña cifrada} de la partida abierta."""

    def __init__(self, avisar, pedir):
        self.avisar, self.pedir, self.cuentas = avisar, pedir, {}
        self.carpeta = self.vista_de = None
        self.clientes = {}  # socket → {'nombre': None hasta dar la clave, 'buf', 'tiene': None hasta «tengo»}
        self.hashes = {}  # ruta → (mtime, tamaño, sha256): no releer la imagen en cada cambio de vida
        self.tcp = QTcpServer()
        self.tcp.newConnection.connect(self.entra)

    def escuchar(self, puerto=PUERTO):
        return self.tcp.listen(QHostAddress.SpecialAddress.Any, puerto)

    def cerrar(self):
        for s in list(self.clientes):
            s.disconnectFromHost()
        self.tcp.close()

    def nombres(self):
        return [c['nombre'] for c in self.clientes.values() if c['nombre']]

    def entra(self):
        while self.tcp.hasPendingConnections():
            s = self.tcp.nextPendingConnection()
            self.clientes[s] = {'nombre': None, 'buf': bytearray(), 'tiene': None}
            s.readyRead.connect(lambda s=s: self.lee(s))
            s.disconnected.connect(lambda s=s: self.sale(s))

    def sale(self, s):
        c = self.clientes.pop(s, None)
        s.deleteLater()
        if c and c['nombre']:
            self.avisar(f"{c['nombre']} se ha ido")

    def lee(self, s):
        c = self.clientes.get(s)
        if c is None:
            return
        try:
            mensajes = lineas(c['buf'], s.readAll().data(), MAX_JUGADOR)
        except ValueError:
            s.abort()
            return
        for m in mensajes:
            self.atiende(s, c, m)

    def atiende(self, s, c, m):
        if c['nombre'] is None:
            usuario = m.get('usuario')
            if m.get('tipo') == 'hola' and isinstance(usuario, str) and comprueba(m.get('clave'), self.cuentas.get(usuario)) \
                    and usuario not in self.nombres():
                c['nombre'] = usuario
                self.avisar(f"{c['nombre']} se ha unido")
                self.presenta(s, c)
            else:
                envia(s, {'tipo': 'error', 'texto': 'Usuario o contraseña incorrectos (o ese usuario ya está dentro)'})
                s.disconnectFromHost()
        elif m.get('tipo') == 'tengo' and isinstance(m.get('archivos'), dict):
            c['tiene'] = {k: v for k, v in m['archivos'].items() if isinstance(k, str) and isinstance(v, str)}
            self.envia_vista(s, c)
        elif c['tiene'] is not None and m.get('tipo') in ('recurso', 'descanso', 'tirada', 'ataque', 'listo'):
            self.pedir(c['nombre'], m)

    def difunde(self, mensaje):
        """A todos los que ya están dentro (p. ej. una tirada: todos ven el dado)."""
        for s, c in self.clientes.items():
            if c['tiene'] is not None:
                envia(s, mensaje)

    def avisa(self, usuario, texto):
        for s, c in self.clientes.items():
            if c['nombre'] == usuario:
                envia(s, {'tipo': 'aviso', 'texto': texto})

    def presenta(self, s, c):
        """Nombre de la partida: el jugador abre (o crea) su espejo y dice qué tiene."""
        c['tiene'] = None
        if self.carpeta:
            envia(s, {'tipo': 'partida', 'nombre': self.carpeta.stem})

    def publicar(self, carpeta, vista_de, cuentas):
        otra = carpeta != self.carpeta
        self.carpeta, self.vista_de, self.cuentas = carpeta, vista_de, cuentas
        for s, c in list(self.clientes.items()):
            if c['nombre'] and c['nombre'] not in cuentas:  # el máster le quitó la cuenta, o cambió de partida
                envia(s, {'tipo': 'error', 'texto': 'Ya no tienes cuenta en esta partida'})
                s.disconnectFromHost()
                c['nombre'] = c['tiene'] = None  # hasta que se cierre, no recibe nada más
        for s, c in self.clientes.items():
            if c['nombre'] and otra:
                self.presenta(s, c)
            elif c['tiene'] is not None:
                self.envia_vista(s, c)

    def hash(self, rel):
        st = (self.carpeta / rel).stat()
        cached = self.hashes.get(rel)
        if not cached or cached[:2] != (st.st_mtime_ns, st.st_size):
            cached = self.hashes[rel] = (st.st_mtime_ns, st.st_size, sha(self.carpeta / rel))
        return cached[2]

    def envia_vista(self, s, c):
        if not self.vista_de:
            return
        v = self.vista_de(c['nombre'])
        portraits = [a.get('retrato', '') for a in v.get('aspecto', {}).values()]
        needed = [rel for rel in dict.fromkeys([v['escena'], *v['fichas'], *v['notas'], *portraits])
                  if rel and segura(rel) and (self.carpeta / rel).is_file()]
        gone = sorted(set(c['tiene']) - set(needed))  # lo que el máster ya no deja ver sale también del espejo
        if gone:
            envia(s, {'tipo': 'borra', 'rutas': gone})
            for old in gone:
                del c['tiene'][old]
        for rel in needed:
            if c['tiene'].get(rel) != self.hash(rel):
                datos = (self.carpeta / rel).read_bytes()
                envia(s, {'tipo': 'archivo', 'ruta': rel, 'datos': base64.b64encode(datos).decode()})
                c['tiene'][rel] = self.hash(rel)
        envia(s, {'tipo': 'vista', 'vista': v})


class Cliente:
    """En la app del jugador. Guarda el espejo en raiz/<partida>.mesa y llama a al_ver(carpeta, vista);
    al_dado(quien, caras, tiradas, total) cuando alguien tira."""

    def __init__(self, raiz, al_ver, avisar, al_dado=lambda *a: None):
        self.raiz, self.al_ver, self.avisar, self.al_dado = Path(raiz), al_ver, avisar, al_dado
        self.carpeta, self.buf, self.hola = None, bytearray(), {}
        self.sock = QTcpSocket()
        self.sock.connected.connect(lambda: envia(self.sock, self.hola))
        self.sock.readyRead.connect(self.lee)
        self.sock.disconnected.connect(lambda: self.avisar('Desconectado del máster'))
        self.sock.errorOccurred.connect(lambda _: self.avisar(f'Sin conexión: {self.sock.errorString()}'))

    def conectar(self, host, usuario, clave, puerto=PUERTO):
        self.sock.abort()
        self.buf.clear()
        self.hola = {'tipo': 'hola', 'usuario': usuario, 'clave': clave}
        self.avisar(f'Conectando con {host}…')
        self.sock.connectToHost(host, puerto)

    def pide(self, mensaje):
        """Petición al máster (recurso, descanso): él la valida y la vista nueva trae el resultado."""
        if self.sock.state() == QAbstractSocket.SocketState.ConnectedState:
            envia(self.sock, mensaje)

    def lee(self):
        try:
            mensajes = lineas(self.buf, self.sock.readAll().data(), MAX_MASTER)
        except ValueError:
            self.sock.abort()
            self.avisar('El máster ha mandado algo que no se entiende')
            return
        for m in mensajes:
            try:
                self.atiende(m)
            except (OSError, ValueError, TypeError, KeyError) as error:
                self.avisar(f'No se pudo guardar la partida: {error}')

    def atiende(self, m):
        tipo = m.get('tipo')
        if tipo in ('error', 'aviso'):
            self.avisar(str(m.get('texto')))
        elif tipo == 'partida':
            nombre = str(m.get('nombre', ''))
            if not nombre or nombre.startswith('.') or Path(nombre).name != nombre:
                raise ValueError('nombre de partida raro')
            self.carpeta = self.raiz / f'{nombre}.mesa'
            self.carpeta.mkdir(parents=True, exist_ok=True)
            self.avisar(f'En la partida «{nombre}»')
            envia(self.sock, {'tipo': 'tengo', 'archivos': manifiesto(self.carpeta)})
        elif tipo == 'archivo' and self.carpeta and segura(m.get('ruta')):
            escribe(self.carpeta / m['ruta'], base64.b64decode(m['datos'], validate=True))
        elif tipo == 'dado':
            tiradas, quien = m['tiradas'], m.get('quien')
            if not (quien is None or segura(quien)) or not all(isinstance(x, int) for x in tiradas[:20]):
                raise ValueError('tirada rara')
            self.avisar(str(m.get('texto', '')))
            self.al_dado(quien, int(m['caras']), tiradas[:20], int(m['total']))
        elif tipo == 'borra' and self.carpeta and isinstance(m.get('rutas'), list):
            for rel in filter(segura, m['rutas']):
                (self.carpeta / rel).unlink(missing_ok=True)
        elif tipo == 'vista' and self.carpeta and isinstance(m.get('vista'), dict):
            v = m['vista']
            rels = [*v['personajes'], *v['fichas'], *v['notas'], *v['listos']] + ([v['mio']] if v['mio'] else [])
            if not (v['escena'] == '' or segura(v['escena'])) or not all(map(segura, rels)):
                raise ValueError('ruta fuera de la partida')
            escribe(self.carpeta / 'proyecto.json', json.dumps(espejo(v), ensure_ascii=False, indent=2).encode())
            self.al_ver(self.carpeta, v)
