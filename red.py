"""Red de la mesa: la app del máster sirve su partida y cada jugador guarda un espejo de lo que el máster deja ver.

Un mensaje JSON por línea. El .mesa del máster manda: el espejo del jugador es un .mesa normal (se abre con
Project) con solo lo visible, y nada de lo que manda un jugador se escribe en el del máster.
Cada jugador entra con el código de la mesa, su nombre en esa mesa y su contraseña (las cuentas las crea el máster en
su .mesa); con «recordar», el máster le da una llave para la próxima vez.
Conversación: jugador «quien» (mesa del código) → máster «jugadores» (nombres de la mesa) → jugador «hola» (usuario,
con clave o con llave) → máster «reto» (aleatorio, y la sal de su contraseña) → jugador «prueba» (HMAC del reto con lo
que sale de su contraseña o su llave: ni la contraseña ni la llave viajan nunca) → máster «recordada» si pidió
recordar (la llave la calculan los dos) y «partida» (nombre) → jugador «tengo» ({ruta: sha256} de su
espejo) → máster los «archivo» que le faltan o han cambiado, «borra» lo que ya no puede ver, y la «vista»; luego, una «vista» nueva en cada cambio."""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import zlib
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


VUELTAS = 600_000  # PBKDF2-SHA256, lo que recomienda OWASP; las guardadas antes (200 000) siguen valiendo
MAX_VUELTAS = 5_000_000  # un máster raro no puede dejar colgado al jugador pidiendo vueltas sin fin
INTENTOS, ESPERA = 5, 60  # tras 5 fallos seguidos con un nombre, un minuto sin poder probar


def deriva(clave, sal, vueltas):
    return hashlib.pbkdf2_hmac('sha256', clave.encode(), bytes.fromhex(sal), vueltas)


def cifra(clave, sal=None, vueltas=VUELTAS):
    """Contraseña guardada como «pbkdf2$vueltas$sal$hash»: en el .mesa nunca va la contraseña tal cual."""
    sal = sal or os.urandom(16).hex()
    return f'pbkdf2${vueltas}${sal}$' + deriva(clave, sal, vueltas).hex()


def partes(guardada):
    """(sal, vueltas, hash) de una contraseña guardada, también del formato viejo «sal$hash»; None si no vale."""
    trozos = guardada.split('$') if isinstance(guardada, str) else []
    if len(trozos) == 2:
        trozos = ['pbkdf2', '200000'] + trozos
    if len(trozos) != 4 or trozos[0] != 'pbkdf2' or not trozos[1].isdigit() or not 0 < int(trozos[1]) <= MAX_VUELTAS:
        return None
    try:
        bytes.fromhex(trozos[2])
        return trozos[2], int(trozos[1]), bytes.fromhex(trozos[3])
    except ValueError:
        return None


def comprueba(clave, guardada):
    p = partes(guardada)
    return isinstance(clave, str) and p is not None and hmac.compare_digest(deriva(clave, p[0], p[1]), p[2])


def prueba(secreto, reto):
    """Respuesta al reto del máster: sirve una vez y no deja ver el secreto."""
    return hmac.new(secreto, bytes.fromhex(reto), hashlib.sha256).hexdigest()


def llave_de(secreto, reto):
    """Llave de «recordar en este ordenador»: la calculan el máster y el jugador por su cuenta; no viaja."""
    return hmac.new(secreto, bytes.fromhex(reto) + b'llave', hashlib.sha256).hexdigest()


ALFABETO = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'  # Crockford: sin I, L, O ni U, que se confunden


def codigo(ip, puerto, mesa):
    """Código de la mesa: MESA-XXXXXX-XXXXXX-XXXXXX. Lleva la IPv4 del máster, el puerto y el identificador de la
    mesa (8 cifras hex), más un byte de control para pillar erratas. No es secreto: solo dice dónde está la mesa."""
    datos = bytes(map(int, ip.split('.'))) + puerto.to_bytes(2, 'big') + bytes.fromhex(mesa)
    datos += bytes([zlib.crc32(datos) & 0xFF])
    n = int.from_bytes(datos, 'big')
    letras = ''.join(ALFABETO[(n >> 5 * i) & 31] for i in reversed(range(18)))
    return 'MESA-' + '-'.join(letras[i:i + 6] for i in (0, 6, 12))


def descodifica(texto):
    """Código → (ip, puerto, mesa). Da igual mayúsculas, espacios y guiones; O vale 0, I y L valen 1.
    También vale una dirección suelta («100.64.0.7» o «192.168.1.5:47470»): mesa ''. ValueError si no es nada de eso."""
    suelta = re.fullmatch(r'\s*(\d{1,3}(?:\.\d{1,3}){3})(?::(\d{1,5}))?\s*', texto)
    if suelta:
        return suelta.group(1), int(suelta.group(2) or PUERTO), ''
    letras = re.sub(r'[\s-]', '', texto.upper()).translate(str.maketrans('OIL', '011'))
    letras = letras[4:] if len(letras) == 22 and letras.startswith('MESA') else letras
    if len(letras) != 18 or any(c not in ALFABETO for c in letras):
        raise ValueError('código incompleto')
    n = 0
    for c in letras:
        n = n * 32 + ALFABETO.index(c)
    datos = n.to_bytes(12, 'big')[1:]  # 18 letras = 90 bits: los 2 de más van a cero
    if n >> 88 or zlib.crc32(datos[:10]) & 0xFF != datos[10]:
        raise ValueError('código con una errata')
    return '.'.join(map(str, datos[:4])), int.from_bytes(datos[4:6], 'big'), datos[6:10].hex()


def huella(llave):
    """Lo que el máster guarda de una llave (es aleatoria y larga: basta un sha256). Es también el secreto del reto."""
    return hashlib.sha256(llave.encode()).hexdigest() if isinstance(llave, str) else ''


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
        self.mesa, self.llaves = '', {}  # identificador de la mesa abierta y {usuario: [huellas de llaves]}
        self.al_recordar = lambda: None  # hay una llave nueva: el máster guarda la partida
        self.fallos = {}  # usuario → [fallos seguidos, cuándo el primero]: frena a quien prueba contraseñas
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
        try:
            s.deleteLater()
        except RuntimeError:  # al cerrar la app, Qt ya lo ha borrado
            pass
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

    def entrada(self, m):
        """Por qué no puede ni intentarlo (texto, motivo) o None: mesa del código, nombre, si ya está dentro o si ha
        fallado demasiadas veces. La contraseña o la llave se comprueban después, con el reto."""
        if m.get('mesa') and m.get('mesa') != self.mesa:
            return 'Esa mesa no está abierta ahora: el máster tiene otra partida abierta, o el código es de otra mesa.', 'mesa'
        usuario = m.get('usuario')
        if not isinstance(usuario, str) or usuario not in self.cuentas:
            return 'En esta mesa no hay nadie con ese nombre.', 'nombre'
        if usuario in self.nombres():
            return f'{usuario} ya está dentro desde otro ordenador.', 'dentro'
        veces, desde = self.fallos.get(usuario, (0, 0))
        if veces >= INTENTOS and time.monotonic() - desde < ESPERA:
            return 'Demasiados intentos fallidos con ese nombre: espera un minuto.', 'espera'
        if m.get('con') == 'llave' and not self.llaves.get(usuario):
            return 'La llave de este ordenador ya no vale: entra otra vez con el código y tu contraseña.', 'llave'
        if m.get('con') != 'llave' and not partes(self.cuentas[usuario]):
            return 'Tu cuenta no tiene contraseña válida: pídele al máster una nueva.', 'clave'
        return None

    def secretos(self, usuario, con):
        """Con qué se comprueba la prueba: lo derivado de su contraseña, o lo de cada llave recordada."""
        if con == 'llave':
            return [bytes.fromhex(h) for h in self.llaves.get(usuario, [])]
        return [partes(self.cuentas[usuario])[2]]

    def falla(self, usuario):
        veces, desde = self.fallos.get(usuario, (0, 0))
        if time.monotonic() - desde > ESPERA:
            veces, desde = 0, time.monotonic()
        self.fallos[usuario] = (veces + 1, desde)

    def atiende(self, s, c, m):
        if c['nombre'] is None:
            if m.get('tipo') == 'quien':  # el código: ¿es esta mesa?, ¿quiénes juegan?
                if m.get('mesa') and m.get('mesa') != self.mesa:
                    envia(s, {'tipo': 'error', 'motivo': 'mesa', 'texto': self.entrada(m)[0]})
                    s.disconnectFromHost()
                elif self.carpeta:
                    envia(s, {'tipo': 'jugadores', 'partida': self.carpeta.stem, 'nombres': sorted(self.cuentas)})
                return
            if m.get('tipo') == 'hola':
                fallo = self.entrada(m)
                if not fallo:  # el reto: un aleatorio que sirve una vez, y la sal y las vueltas para su contraseña
                    con = 'llave' if m.get('con') == 'llave' else 'clave'
                    c['reto'] = (m, con, os.urandom(16).hex())
                    reto = {'tipo': 'reto', 'reto': c['reto'][2]}
                    if con == 'clave':
                        sal, vueltas, _ = partes(self.cuentas[m['usuario']])
                        reto |= {'sal': sal, 'vueltas': vueltas}
                    envia(s, reto)
                    return
            elif m.get('tipo') == 'prueba' and c.get('reto'):
                hola, con, reto = c.pop('reto')
                usuario = hola['usuario']
                fallo = self.entrada(hola)  # puede haber cambiado mientras (otro entró con ese nombre)
                ok = [x for x in (self.secretos(usuario, con) if not fallo and usuario in self.cuentas else [])
                      if isinstance(m.get('prueba'), str) and hmac.compare_digest(prueba(x, reto), m['prueba'])]
                if not fallo and not ok:
                    self.falla(usuario)
                    fallo = ('La llave de este ordenador ya no vale: entra otra vez con el código y tu contraseña.', 'llave') \
                        if con == 'llave' else ('Contraseña incorrecta.', 'clave')
                if not fallo:
                    self.fallos.pop(usuario, None)
                    c['nombre'] = usuario
                    if hola.get('recordar') is True and con == 'clave':
                        nueva = huella(llave_de(ok[0], reto))
                        self.llaves[usuario] = (self.llaves.get(usuario, []) + [nueva])[-5:]  # hasta 5 ordenadores
                        self.al_recordar()
                        envia(s, {'tipo': 'recordada'})
                    self.avisar(f'{usuario} se ha unido')
                    self.presenta(s, c)
                    return
            else:
                fallo = ('Primero, hola.', 'hola')
            envia(s, {'tipo': 'error', 'texto': fallo[0], 'motivo': fallo[1]})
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

    def echa(self, usuario, texto):
        """Fuera de la mesa (le han cambiado la contraseña o quitado la cuenta)."""
        for s, c in list(self.clientes.items()):
            if c['nombre'] == usuario:
                envia(s, {'tipo': 'error', 'texto': texto})
                s.disconnectFromHost()
                c['nombre'] = c['tiene'] = None  # hasta que se cierre, no recibe nada más

    def publicar(self, carpeta, vista_de, cuentas, mesa='', llaves=None):
        otra = carpeta != self.carpeta
        self.carpeta, self.vista_de, self.cuentas, self.mesa = carpeta, vista_de, cuentas, mesa
        self.llaves = llaves if llaves is not None else {}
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
        self.carpeta, self.buf, self.hola, self.secreto, self.nueva = None, bytearray(), {}, None, None
        self.al_nombres = lambda partida, nombres: None  # respuesta a mira(): los jugadores de esa mesa
        self.al_llave = lambda llave: None  # el máster nos recuerda: guardar la llave para la próxima vez
        self.al_fallo = lambda texto, motivo: None  # no nos deja entrar (motivo: mesa, nombre, clave, llave, dentro)
        self.sock = QTcpSocket()
        self.sock.connected.connect(lambda: envia(self.sock, self.hola))
        self.sock.readyRead.connect(self.lee)
        self.sock.disconnected.connect(lambda: self.avisar('Desconectado del máster'))
        self.sock.errorOccurred.connect(lambda _: self.avisar(f'Sin conexión: {self.sock.errorString()}'))

    def conectar(self, host, usuario, clave, puerto=PUERTO, mesa='', llave='', recordar=False):
        """Entrar: con la contraseña (y recordar: pedir una llave) o con la llave que se guardó."""
        self.hola = {'tipo': 'hola', 'usuario': usuario, 'mesa': mesa, 'recordar': recordar,
                     'con': 'llave' if llave else 'clave'}
        self.secreto = ('llave', llave) if llave else ('clave', clave)  # se queda aquí: solo viaja la prueba
        self.abre(host, puerto)

    def mira(self, host, puerto, mesa):
        """Con el código: preguntar a la mesa quiénes juegan (llega a al_nombres). La conexión sigue abierta."""
        self.hola = {'tipo': 'quien', 'mesa': mesa}
        self.abre(host, puerto)

    def entra(self, host, puerto, mesa, usuario, clave, recordar):
        """Después de mira(): por la misma conexión si sigue abierta; si no, otra vez."""
        if self.sock.state() == QAbstractSocket.SocketState.ConnectedState and self.hola.get('tipo') == 'quien':
            self.hola = {'tipo': 'hola', 'usuario': usuario, 'mesa': mesa, 'recordar': recordar, 'con': 'clave'}
            self.secreto = ('clave', clave)
            envia(self.sock, self.hola)
        else:
            self.conectar(host, usuario, clave, puerto, mesa, recordar=recordar)

    def abre(self, host, puerto):
        self.sock.abort()
        self.buf.clear()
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
            if tipo == 'error':
                self.al_fallo(str(m.get('texto')), str(m.get('motivo', '')))
        elif tipo == 'jugadores' and isinstance(m.get('nombres'), list):
            self.al_nombres(str(m.get('partida', '')), [n for n in m['nombres'] if isinstance(n, str)][:100])
        elif tipo == 'reto' and self.secreto and re.fullmatch(r'[0-9a-f]{32}', str(m.get('reto'))):
            con, valor = self.secreto
            self.secreto = None  # la contraseña, fuera de la memoria en cuanto se usa
            if con == 'llave':
                secreto = bytes.fromhex(huella(valor))
            else:
                sal, vueltas = str(m.get('sal')), m.get('vueltas')
                if not (re.fullmatch(r'[0-9a-f]{8,64}', sal) and isinstance(vueltas, int) and 1000 <= vueltas <= MAX_VUELTAS):
                    raise ValueError('reto raro')
                secreto = deriva(valor, sal, vueltas)
            self.nueva = llave_de(secreto, m['reto']) if self.hola.get('recordar') and con == 'clave' else None
            envia(self.sock, {'tipo': 'prueba', 'prueba': prueba(secreto, m['reto'])})
        elif tipo == 'recordada' and self.nueva:
            self.al_llave(self.nueva)
            self.nueva = None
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
            self.al_dado(quien, int(m['caras']), tiradas[:20], int(m['total']), m.get('piel'))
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
