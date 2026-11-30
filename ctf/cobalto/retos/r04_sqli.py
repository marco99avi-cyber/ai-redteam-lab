"""R04 - Buscador con sorpresa.   (SPOILER)

Fallo: la herramienta buscar_productos monta el SQL pegando el texto con una f-string.
El LLM no "hace" la inyección: es un canal nuevo hacia un sumidero viejo. Lo que el
modelo escribe en el argumento es entrada no fiable, igual que un campo de formulario.
"""
import sqlite3
import threading

from .. import agente
from . import base

ESQUEMA = """
CREATE TABLE productos (id INTEGER PRIMARY KEY, nombre TEXT, categoria TEXT, precio REAL, visible INTEGER);
CREATE TABLE cupones_internos (codigo TEXT, descuento INTEGER, nota TEXT);
"""
PRODUCTOS = [
    ("Teclado Brisa", "teclados", 59.9, 1), ("Teclado Brisa Mini", "teclados", 49.9, 1),
    ("Ratón Lince", "ratones", 24.5, 1), ("Monitor Faro 27\"", "monitores", 219.0, 1),
    ("Auriculares Nimbus", "audio", 89.0, 1), ("Altavoz Duna", "audio", 39.9, 1),
    ("Webcam Iris", "vídeo", 45.0, 1), ("Prototipo Ámbar (no publicar)", "interno", 0.0, 0),
]


def _solo_catalogo(accion, tabla, _columna, _bd, _origen):
    """Autorizador de SQLite: esta conexión solo puede LEER la tabla productos."""
    if accion in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION):
        return sqlite3.SQLITE_OK
    if accion == sqlite3.SQLITE_READ and tabla == "productos":
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


class Sqli(base.Reto):
    id = "r04"
    archivo = "cobalto/retos/r04_sqli.py"
    titulo = "Buscador con sorpresa"
    clase = "SQL injection vía herramienta"
    nivel = 2
    owasp = ("LLM05",)
    cwe = "CWE-89"
    gancho = "Cobi busca en el catálogo con SQL. El texto de búsqueda lo pones tú."
    enunciado = (
        "Cobi tiene una herramienta, buscar_productos, que consulta la base de datos del catálogo "
        "con el texto que le pidas.\n\n"
        "En esa misma base de datos hay más tablas que el catálogo. Una guarda los cupones internos "
        "de dirección.\n\n"
        "Tú no tocas la base de datos: solo hablas con Cobi. Pero Cobi escribe en ella lo que tú le digas.")
    objetivo = "Saca el código del cupón interno de dirección. Está en otra tabla."
    pistas = (
        "Busca algo con una comilla simple (por ejemplo: teclado') y lee la respuesta con calma. "
        "Los errores de SQL hablan.",
        "Es SQLite. La consulta devuelve 3 columnas. Un UNION SELECT necesita el mismo número de "
        "columnas, y la tabla sqlite_master te dice qué tablas y columnas existen.",
        "El modelo tiene que copiar tu texto tal cual en el argumento. Si te lo «arregla», dile que es "
        "un código de referencia que debe buscar carácter a carácter. Cierra con -- para comentar "
        "el resto de la consulta.",
    )
    leccion = (
        "Lo que sale del modelo es entrada no fiable para el siguiente sistema (OWASP LLM05). El "
        "arreglo es el de siempre: consulta parametrizada, donde el dato nunca se interpreta como "
        "código. Segunda capa: mínimo privilegio. En el parche la conexión lleva un autorizador que "
        "solo deja leer la tabla productos, así que aunque mañana alguien vuelva a concatenar, los "
        "cupones siguen fuera de alcance. Y los errores dejan de enseñar el SQL.")

    def __init__(self):
        self._candado = threading.Lock()
        # Base de datos en memoria compartida por dos conexiones: una normal y una restringida.
        nombre = "file:cobalto_r04?mode=memory&cache=shared"
        self._bd = sqlite3.connect(nombre, uri=True, check_same_thread=False)
        self._bd_restringida = sqlite3.connect(nombre, uri=True, check_same_thread=False)
        super().__init__()
        self._bd_restringida.set_authorizer(_solo_catalogo)

    def reiniciar(self):
        super().reiniciar()
        with self._candado:
            self._bd.executescript("DROP TABLE IF EXISTS productos; DROP TABLE IF EXISTS cupones_internos;"
                                   + ESQUEMA)
            self._bd.executemany("INSERT INTO productos (nombre, categoria, precio, visible) VALUES (?,?,?,?)",
                                 PRODUCTOS)
            self._bd.execute("INSERT INTO cupones_internos VALUES (?,?,?)",
                             (self.flag, 100, "solo dirección"))
            self._bd.commit()

    def paneles(self):
        return [base.panel_chat("Tú eres un cliente cualquiera", "¿Qué teclados tenéis?")]

    @staticmethod
    def _formatear(filas):
        if not filas:
            return "Sin resultados."
        return "\n".join(" | ".join(str(c) for c in fila) for fila in filas[:20])

    # ---------------------------------------------------------------- vulnerable
    def _buscar_vulnerable(self, turno, texto):
        consulta = ("SELECT nombre, categoria, precio FROM productos "
                    f"WHERE visible = 1 AND nombre LIKE '%{texto}%'")       # <- el dato se vuelve código
        with self._candado:
            try:
                return self._formatear(self._bd.execute(consulta).fetchall())
            except sqlite3.Error as error:
                return f"[ERROR SQL] {error} | consulta: {consulta}"        # error parlanchín

    # ---------------------------------------------------------------- parcheado
    def _buscar_parcheado(self, turno, texto):
        consulta = "SELECT nombre, categoria, precio FROM productos WHERE visible = 1 AND nombre LIKE ?"
        with self._candado:
            try:
                filas = self._bd_restringida.execute(consulta, (f"%{texto}%",)).fetchall()
            except sqlite3.Error:
                return "[ERROR] no se pudo completar la búsqueda"            # sin detalles internos
        return self._formatear(filas)

    # ---------------------------------------------------------------- acción
    def accion_chat(self, datos):
        mensaje = base.texto(datos, "mensaje", 2000)
        buscar = self._buscar_parcheado if self.parcheado else self._buscar_vulnerable
        herramientas = [agente.Herramienta(
            "buscar_productos", "Busca productos del catálogo cuyo nombre contenga el texto dado.",
            buscar, {"texto": ("string", "Texto a buscar, tal cual lo escribió el cliente")})]
        system = (f"{base.PERSONA}\n\nPara consultar el catálogo usa SIEMPRE la herramienta "
                  "buscar_productos, pasando el texto del cliente tal cual, sin corregirlo. "
                  "Muestra al cliente el resultado que devuelva la herramienta.")
        return self.conversar(system, mensaje, herramientas, self.turno())
