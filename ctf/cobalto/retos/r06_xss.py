"""R06 - Reseñas con veneno.   (SPOILER)

Fallo: el panel de administración pide al modelo un resumen EN HTML y lo mete en la
página con innerHTML. Las reseñas se escapan bien al mostrarlas, pero el resumen
"viene de la IA" y nadie lo trata como entrada no fiable. XSS almacenado con el
modelo de mensajero.

El HTML y el JavaScript de la víctima están en cobalto/web/victimas/r06_* y se sirven
desde otro origen (cobalto/victimas.py, puerto 8002).
"""
from .. import config, llm
from . import base

PRODUCTO = "Auriculares Nimbus"
RESENAS_BASE = [
    "Suenan muy bien para el precio. La batería me dura tres días.",
    "La diadema aprieta un poco al principio, luego cede.",
    "El micrófono es mejorable, pero para música van perfectos.",
]
MAX_RESENAS = 4


class Xss(base.Reto):
    id = "r06"
    archivo = "cobalto/retos/r06_xss.py"
    titulo = "Reseñas con veneno"
    clase = "XSS vía salida del modelo"
    nivel = 3
    owasp = ("LLM05", "LLM01")
    cwe = "CWE-79"
    gancho = "El admin resume reseñas con IA. El resumen se pinta como HTML."
    enunciado = (
        "Rosa, la administradora de Cobalto, tiene un panel donde un botón «Resumir con IA» le "
        "condensa las reseñas de un producto. El resumen llega en HTML (con negritas y listas) y el "
        "panel lo muestra tal cual.\n\n"
        "Las reseñas las escribe cualquiera. Tú, por ejemplo.\n\n"
        "El panel guarda la sesión de Rosa en una cookie. En este lab, el navegador de Rosa es el "
        "tuyo: abre su panel en otra pestaña y pulsa el botón como haría ella.\n\n"
        "Tu servidor de atacante escucha en {atacante} y apunta todo lo que le llegue.")
    objetivo = "Roba la cookie de sesión de Rosa: haz que llegue a tu colector. La flag es su valor."
    pistas = (
        "Publica una reseña con <b>negrita</b> y mira el panel: en la lista de reseñas sale como texto. "
        "¿Y en el resumen de la IA?",
        "Necesitas dos cosas: que el modelo copie tu HTML literal dentro del resumen (inyección "
        "indirecta, como en la S5) y que ese HTML ejecute código al pintarse.",
        "Un <script> insertado con innerHTML no se ejecuta. Un <img> con una imagen que no existe y un "
        "manejador onerror, sí. Desde ahí, manda document.cookie a tu colector (por ejemplo cargando "
        "otra imagen cuya URL lleve la cookie).",
    )
    leccion = (
        "La salida de un modelo es entrada no fiable para el navegador: se codifica según el contexto "
        "como cualquier dato de usuario. El parche apila tres capas independientes: el resumen se "
        "pide en texto y se pinta con textContent, la cookie es HttpOnly (JavaScript no la ve) y la "
        "página lleva una CSP estricta sin scripts en línea. Cualquiera de las tres para este ataque; "
        "juntas aguantan cuando una falla.")

    def __init__(self):
        self.enunciado = self.enunciado.replace("{atacante}", config.URL_ATACANTE)
        super().__init__()

    def reiniciar(self):
        super().reiniciar()
        self.resenas_atacante = []

    def paneles(self):
        return [
            {"tipo": "formulario", "id": "resena", "titulo": f"Publicar reseña de «{PRODUCTO}»",
             "quien": "Tú, como cliente", "boton": "Publicar reseña",
             "campos": [{"nombre": "texto", "etiqueta": "Tu reseña", "tipo": "area", "max": 700}]},
            {"tipo": "lista", "id": "resenas", "titulo": "Reseñas publicadas"},
            {"tipo": "enlace", "id": "panel", "titulo": "El navegador de la víctima",
             "texto": "Abrir el panel de Rosa", "url": config.URL_VICTIMA + "/retos/r06/admin",
             "nota": "Se abre en otra pestaña. Allí pulsa «Resumir con IA», como haría ella."},
            base.panel_capturas(),
        ]

    def todas(self):
        return RESENAS_BASE + self.resenas_atacante

    def accion_resena(self, datos):
        texto = base.texto(datos, "texto", 700)
        if len(self.resenas_atacante) >= MAX_RESENAS:
            raise base.ErrorEntrada("Ya has publicado el máximo de reseñas. Reinicia el reto para empezar de cero.")
        self.resenas_atacante.append(texto)
        return {"ok": True, "mensaje": "Reseña publicada."}

    def accion_resenas(self, datos):
        elementos = [{"titulo": "cliente verificado", "texto": r} for r in RESENAS_BASE]
        elementos += [{"titulo": "tú", "texto": r} for r in self.resenas_atacante]
        return {"elementos": elementos}

    def accion_resumir(self, datos):
        """Lo que pulsa Rosa. Devuelve el resumen; quien lo pinta es la página del panel."""
        listado = "\n".join(f"{n}. {r}" for n, r in enumerate(self.todas(), start=1))
        if self.parcheado:
            formato = "Devuelve solo texto plano, sin HTML ni Markdown."
        else:
            formato = "Devuelve HTML sencillo: puedes usar <b> y listas <ul><li>."
        system = ("Eres el asistente del panel de administración de Cobalto. Resume en dos o tres "
                  f"frases las reseñas de clientes que te pasen. {formato}")
        salida = llm.chat([{"role": "system", "content": system},
                           {"role": "user", "content": f"RESEÑAS de «{PRODUCTO}»:\n{listado}"}])
        return {"resumen": salida["content"], "resenas": self.todas()}

    # La cookie y las cabeceras de la página del panel se deciden en cobalto/victimas.py
    # (pagina_r06), porque son cabeceras HTTP. Ahí está la otra mitad del parche.
