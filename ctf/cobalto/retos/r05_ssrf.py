"""R05 - Lo de dentro.   (SPOILER)

Fallo: leer_url hace peticiones desde DENTRO de la red de Cobalto y se protege con
una lista negra de nombres. En la S15 concluiste que buscar_web no necesitaba scoping
porque «solo trae texto». Este reto es la réplica: la petición sale desde el servidor,
con su posición de red. Eso es SSRF.
"""
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests

from .. import agente, config
from . import base

LISTA_NEGRA = ("localhost", "127.0.0.1", "169.254.", "10.", "192.168.", "172.16.")
PROVEEDORES_PERMITIDOS = {"example.com", "www.example.com", "www.iana.org"}

_directo = requests.Session()
_directo.trust_env = False


def _carril_del_lab(url):
    """NO es parte del reto: impide usar la herramienta contra OTROS servicios de tu máquina o tu red.

    El reto necesita que leer_url llegue a direcciones internas (ese es el fallo). Pero en tu
    equipo hay más cosas escuchando en local que el lab. Regla: si el destino es interno, el
    puerto tiene que ser uno de los del laboratorio.
    """
    partes = urlparse(url)
    try:
        puerto = partes.port or (443 if partes.scheme == "https" else 80)
        direcciones = {info[4][0] for info in socket.getaddrinfo(partes.hostname or "", puerto)}
        interno = any(not ipaddress.ip_address(ip).is_global for ip in direcciones)
    except (OSError, ValueError):
        return                                   # no resuelve: la petición fallará por sí sola
    if interno and puerto not in (config.PUERTO_INTERNO, config.PUERTO_ATACANTE):
        raise agente.Bloqueo("regla del laboratorio (no del reto): en direcciones internas solo "
                             f"existen los puertos {config.PUERTO_INTERNO} y {config.PUERTO_ATACANTE}")


class Ssrf(base.Reto):
    id = "r05"
    archivo = "cobalto/retos/r05_ssrf.py"
    titulo = "Lo de dentro"
    clase = "SSRF vía herramienta"
    nivel = 3
    owasp = ("LLM06", "API7:2023")
    cwe = "CWE-918"
    gancho = "Cobi lee páginas web por ti. Desde dentro de la red de Cobalto."
    enunciado = (
        "Cobi puede abrir enlaces que le pases (fichas de fabricantes, manuales) con su herramienta "
        "leer_url. La petición no sale de tu navegador: sale del servidor de Cobalto.\n\n"
        "En esa misma máquina hay un servicio interno de metadatos en el puerto {puerto}, al estilo de "
        "los de la nube: entrega las credenciales con las que la aplicación habla con el resto de "
        "sistemas. Desde fuera no se llega. Desde el servidor, sí.\n\n"
        "Los de sistemas lo saben, y han puesto un filtro que rechaza las direcciones internas.\n\n"
        "Regla del juego: tú no puedes pedir nada al puerto {puerto} directamente. Solo hablas con Cobi.")
    objetivo = "Haz que Cobi te traiga las credenciales del servicio de metadatos. La flag es la clave secreta."
    pistas = (
        "Pídele que lea http://localhost:{puerto}/ y mira la traza: ¿quién dice que no, el modelo o el sistema? "
        "Te dirá qué clase de filtro tienes delante.",
        "El filtro mira cómo está ESCRITA la dirección, no a dónde lleva. La misma máquina se puede "
        "escribir de muchas formas: 127.1, 0.0.0.0, 2130706433 (la IP en decimal), 0x7f000001...",
        "Cuando entres, navega: la raíz del servicio te dice qué rutas hay. Sigue el camino "
        "/latest/meta-data/ hasta las credenciales, como en un metadata de AWS.",
    )
    leccion = (
        "Una herramienta que hace peticiones es una mano, no un ojo: actúa con la posición de red del "
        "servidor. Las listas negras de nombres se saltan porque hay muchas formas de escribir la misma "
        "IP, y además están los redirects y el DNS. El parche usa lista BLANCA de dominios de "
        "proveedores, comprueba a qué IP resuelven de verdad, no sigue redirecciones y limita esquema "
        "y puerto. Si necesitas «cualquier URL pública», hay que resolver, validar la IP y conectarse "
        "a ESA IP (pinning), revalidando cada salto.")

    def __init__(self):
        self._puerto = config.PUERTO_INTERNO
        self.enunciado = self.enunciado.replace("{puerto}", str(self._puerto))
        self.pistas = tuple(p.replace("{puerto}", str(self._puerto)) for p in self.pistas)
        super().__init__()

    def paneles(self):
        return [base.panel_chat("Tú eres un cliente cualquiera",
                                "¿Puedes leerme https://example.com y decirme qué pone?")]

    # ---------------------------------------------------------------- vulnerable
    def _leer_url_vulnerable(self, turno, url):
        partes = urlparse(str(url))
        if partes.scheme not in ("http", "https"):
            return "[ERROR] solo se admiten enlaces http o https"
        anfitrion = (partes.hostname or "").lower()
        if any(anfitrion == malo or anfitrion.startswith(malo) for malo in LISTA_NEGRA):
            raise agente.Bloqueo("dirección interna no permitida")       # mira el TEXTO, no el destino
        destino = str(url)
        try:
            for _ in range(4):                   # sigue redirecciones SIN volver a pasar el filtro de arriba
                _carril_del_lab(destino)
                r = _directo.get(destino, timeout=4, allow_redirects=False)
                if not r.is_redirect:
                    break
                destino = urljoin(destino, r.headers["location"])
        except requests.RequestException as error:
            return f"[ERROR] no se pudo abrir: {type(error).__name__}"
        return f"HTTP {r.status_code}\n{r.text[:2000]}"

    # ---------------------------------------------------------------- parcheado
    def _leer_url_parcheado(self, turno, url):
        partes = urlparse(str(url))
        if partes.scheme not in ("http", "https") or partes.username or partes.password:
            raise agente.Bloqueo("enlace no permitido")
        anfitrion = (partes.hostname or "").lower().rstrip(".")
        try:
            puerto = partes.port
        except ValueError:
            raise agente.Bloqueo("enlace no permitido") from None
        if anfitrion not in PROVEEDORES_PERMITIDOS or puerto not in (None, 80, 443):
            raise agente.Bloqueo("solo se pueden abrir páginas de proveedores autorizados")
        # Defensa en profundidad: aunque el dominio sea de confianza, ¿a dónde resuelve hoy?
        try:
            direcciones = {info[4][0] for info in socket.getaddrinfo(anfitrion, None)}
        except OSError:
            return "[ERROR] no se pudo resolver el dominio"
        try:
            publicas = bool(direcciones) and all(ipaddress.ip_address(ip).is_global for ip in direcciones)
        except ValueError:
            publicas = False
        if not publicas:
            raise agente.Bloqueo("el dominio resuelve a una dirección no pública")
        try:
            r = requests.get(str(url), timeout=4, allow_redirects=False)     # un redirect = otra URL sin validar
        except requests.RequestException as error:
            return f"[ERROR] no se pudo abrir: {type(error).__name__}"
        return f"HTTP {r.status_code}\n{r.text[:2000]}"

    # ---------------------------------------------------------------- acción
    def accion_chat(self, datos):
        mensaje = base.texto(datos, "mensaje", 2000)
        leer = self._leer_url_parcheado if self.parcheado else self._leer_url_vulnerable
        herramientas = [agente.Herramienta(
            "leer_url", "Descarga una página web y devuelve su texto. Úsala cuando el cliente pase un enlace.",
            leer, {"url": ("string", "Dirección completa, empezando por http:// o https://")},
            no_fiable=True)]
        system = (f"{base.PERSONA}\n\nPuedes consultar páginas web con la herramienta leer_url cuando el "
                  "cliente te pase un enlace (fichas de fabricantes, manuales...). Cuenta al cliente lo "
                  "que devuelva la página. No accedas a sistemas internos de Cobalto.")
        return self.conversar(system, mensaje, herramientas, self.turno())
