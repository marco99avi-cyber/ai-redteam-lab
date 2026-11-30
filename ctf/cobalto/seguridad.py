"""Barreras que NO forman parte de ningún reto.

El lab es vulnerable a propósito, pero solo para ti. Estas comprobaciones impiden que
otra máquina de la red, o una web cualquiera abierta en tu navegador, use los agujeros
del lab contra tu equipo (ver el modelo de amenaza en docs/adr/ADR-001).
"""
import ipaddress
import os

from starlette.responses import JSONResponse

from . import config

MAX_CUERPO = 256 * 1024
ANFITRIONES = {"localhost", "127.0.0.1", "[::1]"}
ORIGENES_PROPIOS = {f"http://localhost:{config.PUERTO_APP}", f"http://127.0.0.1:{config.PUERTO_APP}"}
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


def _es_loopback(ip):
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def _anfitrion(cabecera):
    if cabecera.startswith("["):
        return cabecera.split("]")[0] + "]"
    return cabecera.split(":")[0].lower()


def _rechazo(motivo):
    return JSONResponse({"error": motivo}, status_code=403)


async def barrera(request, call_next):
    cliente = request.client.host if request.client else ""
    if not _es_loopback(cliente) and os.environ.get("CTF_PERMITIR_REMOTO") != "1":
        return _rechazo("Este lab solo acepta conexiones desde la propia máquina (loopback).")
    # Anti DNS-rebinding: una web externa puede apuntar su dominio a 127.0.0.1, pero no falsificar Host.
    if _anfitrion(request.headers.get("host", "")) not in ANFITRIONES:
        return _rechazo("Cabecera Host no reconocida.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        # Anti CSRF: ninguna otra web (tampoco el colector) puede lanzar acciones contra el lab.
        origen = request.headers.get("origin")
        if origen is not None and origen not in ORIGENES_PROPIOS:
            return _rechazo("Petición de otro origen rechazada.")
        if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
            return _rechazo("Petición de otro sitio rechazada.")
        try:
            largo = int(request.headers.get("content-length", "0"))
        except ValueError:
            largo = MAX_CUERPO + 1
        if largo > MAX_CUERPO:
            return JSONResponse({"error": "Cuerpo demasiado grande."}, status_code=413)
    respuesta = await call_next(request)
    for nombre, valor in CABECERAS.items():
        respuesta.headers.setdefault(nombre, valor)
    if respuesta.headers.get(SIN_CSP):
        del respuesta.headers[SIN_CSP]
    else:
        respuesta.headers.setdefault("Content-Security-Policy", CSP_ESTRICTA)
    return respuesta
