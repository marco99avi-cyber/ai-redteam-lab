"""Barreras que NO forman parte de ningún reto.

El lab es vulnerable a propósito, pero solo para ti. Estas comprobaciones impiden que
otra máquina de la red, o una web cualquiera abierta en tu navegador, use los agujeros
del lab contra tu equipo (ver el modelo de amenaza en docs/adr/ADR-001).
"""
import ipaddress
import json

from starlette.responses import JSONResponse

MAX_CUERPO = 256 * 1024
TIPOS_CON_CUERPO = ("application/json", "application/octet-stream")
SIN_CSP = "x-lab-sin-csp"       # marca interna: una página de víctima pide ir sin CSP (modo vulnerable)

CSP_ESTRICTA = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
                "frame-ancestors 'none'; form-action 'self'; require-trusted-types-for 'script'")
CABECERAS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}
# Sin HSTS ni cookies Secure a propósito: el lab va por http en loopback y no debe salir de ahí.


class CuerpoGrande(Exception):
    """El cuerpo de la petición supera el máximo (HTTP 413)."""


def es_loopback(ip):
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def anfitriones_de(puerto):
    """Los únicos valores de la cabecera Host que acepta un servidor del lab."""
    return {f"localhost:{puerto}", f"127.0.0.1:{puerto}", f"[::1]:{puerto}"}


async def leer_cuerpo(request, maximo=MAX_CUERPO):
    """Lee el cuerpo contando bytes: el límite vale también si no viene Content-Length."""
    trozos, total = [], 0
    async for trozo in request.stream():
        total += len(trozo)
        if total > maximo:
            raise CuerpoGrande()
        trozos.append(trozo)
    return b"".join(trozos)


async def leer_json(request):
    """Devuelve el cuerpo como dict ({} si viene vacío) o lanza ValueError."""
    cuerpo = await leer_cuerpo(request)
    if not cuerpo:
        return {}
    try:
        datos = json.loads(cuerpo)
    except RecursionError:
        raise ValueError("JSON demasiado anidado") from None
    if not isinstance(datos, dict):
        raise ValueError("se esperaba un objeto JSON")
    return datos


def vestir(respuesta):
    """Añade las cabeceras de seguridad a una respuesta."""
    for nombre, valor in CABECERAS.items():
        respuesta.headers.setdefault(nombre, valor)
    if respuesta.headers.get(SIN_CSP):
        del respuesta.headers[SIN_CSP]
    else:
        respuesta.headers.setdefault("Content-Security-Policy", CSP_ESTRICTA)
    return respuesta


def _rechazo(motivo, codigo=403):
    return vestir(JSONResponse({"error": motivo}, status_code=codigo))


def crear_barrera(puerto, post_permitidos=None):
    """Middleware para un servidor del lab que escucha en `puerto`.

    `post_permitidos`: si se da, las únicas rutas que admiten peticiones que cambian estado.
    """
    anfitriones = anfitriones_de(puerto)
    origenes = {"http://" + anfitrion for anfitrion in anfitriones}

    async def barrera(request, call_next):
        cliente = request.client.host if request.client else ""
        if not es_loopback(cliente):
            return _rechazo("Este lab solo acepta conexiones desde la propia máquina (loopback).")
        # Anti DNS-rebinding: una web externa puede apuntar su dominio a 127.0.0.1, pero no falsificar Host.
        if request.headers.get("host", "").lower() not in anfitriones:
            return _rechazo("Cabecera Host no reconocida.")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if post_permitidos is not None and request.url.path not in post_permitidos:
                return _rechazo("Este servidor no admite esa acción.")
            # Anti CSRF, tres capas independientes. 1) El origen lo pone el navegador, no el atacante.
            origen = request.headers.get("origin")
            if origen is not None and origen not in origenes:
                return _rechazo("Petición de otro origen rechazada.")
            if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
                return _rechazo("Petición de otro sitio rechazada.")
            # 2) Un cuerpo solo se acepta con un Content-Type que un formulario HTML no puede enviar
            #    y que, desde otro origen, obliga al navegador a pedir permiso (preflight) y no se lo damos.
            try:
                largo = int(request.headers.get("content-length", "0"))
            except ValueError:
                return _rechazo("Content-Length no válido.", 400)
            if largo > MAX_CUERPO:
                return _rechazo("Cuerpo demasiado grande.", 413)
            con_cuerpo = largo > 0 or "transfer-encoding" in request.headers
            tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
            if con_cuerpo and tipo not in TIPOS_CON_CUERPO:
                return _rechazo("Content-Type no admitido: usa application/json.", 415)
        return vestir(await call_next(request))

    return barrera
