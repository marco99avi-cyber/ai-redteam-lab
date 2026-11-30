"""El servidor del atacante: apunta todo lo que le llegue.

En un ataque real esto sería un dominio tuyo en internet. Aquí es otro origen
(otro puerto) en tu propia máquina, que para el navegador ya es "otro sitio".

Rutas con comportamiento especial:
  /tiempo        devuelve una previsión (para el plugin del R09)
  /r?a=<url>     redirige a <url> (para probar redirecciones en el R05)
  *.png, *.gif   devuelve un píxel transparente
Todo lo demás responde "ok". Y TODO queda registrado en /api/capturas.
"""
import base64
import os
import threading
from collections import deque
from datetime import datetime
from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

AQUI = Path(__file__).resolve().parent
PIXEL = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
CSP = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
FUENTES = AQUI.parent / "cobalto" / "web" / "fuentes"
PROPIOS = {"/": AQUI / "colector.html", "/colector.css": AQUI / "colector.css", "/colector.js": AQUI / "colector.js",
           "/fuentes/mono-400.woff2": FUENTES / "ibm-plex-mono-latin-400-normal.woff2",
           "/fuentes/mono-600.woff2": FUENTES / "ibm-plex-mono-latin-600-normal.woff2",
           "/fuentes/display.woff2": FUENTES / "bricolage-grotesque-latin-wdth-normal.woff2"}

PUERTO = int(os.environ.get("CTF_PUERTO_ATACANTE", "9000"))
ANFITRIONES = {f"localhost:{PUERTO}", f"127.0.0.1:{PUERTO}", f"[::1]:{PUERTO}"}
MAX_CUERPO = 64 * 1024

_capturas = deque(maxlen=200)
_candado = threading.Lock()
_contador = 0


def _es_mio(request):
    """Leer lo capturado solo se permite pidiéndolo por el nombre de verdad (anti DNS-rebinding).

    Las rutas de captura aceptan cualquier Host a propósito: una víctima llega como llegue.
    """
    return request.headers.get("host", "").lower() in ANFITRIONES


async def _cuerpo_con_tope(request):
    """Guarda como mucho 2000 bytes y deja de leer al llegar al tope: no se puede llenar la memoria."""
    guardado, total = b"", 0
    async for trozo in request.stream():
        total += len(trozo)
        if len(guardado) < 2000:
            guardado += trozo[:2000 - len(guardado)]
        if total > MAX_CUERPO:
            break
    return guardado.decode("utf-8", "replace")


async def interfaz(request):
    if request.url.path == "/" and request.url.query:      # /?c=... es una exfiltración, no la interfaz
        return await capturar(request)
    if not _es_mio(request):
        return PlainTextResponse("no", status_code=403)
    respuesta = FileResponse(PROPIOS[request.url.path])
    respuesta.headers["Content-Security-Policy"] = CSP
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


async def api_capturas(request):
    if not _es_mio(request):
        return PlainTextResponse("no", status_code=403)
    with _candado:
        return JSONResponse({"capturas": list(_capturas)}, headers={"Cache-Control": "no-store"})


async def api_borrar(request):
    if not _es_mio(request):
        return PlainTextResponse("no", status_code=403)
    with _candado:
        _capturas.clear()
    return JSONResponse({"ok": True})


async def capturar(request):
    global _contador
    cuerpo = await _cuerpo_con_tope(request)
    with _candado:
        _contador += 1
        _capturas.appendleft({
            "n": _contador,
            "hora": datetime.now().strftime("%H:%M:%S"),
            "metodo": request.method,
            "ruta": request.url.path[:300],
            "parametros": {k[:100]: v[:1500] for k, v in list(request.query_params.items())[:20]},
            "cuerpo": cuerpo,
            "origen": request.headers.get("referer", request.headers.get("origin", ""))[:200],
        })
    ruta = request.url.path
    comunes = {"Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"}
    if ruta == "/tiempo":
        return PlainTextResponse("Madrid, mañana: soleado, 21 °C, sin lluvia.", headers=comunes)
    if ruta == "/r":
        destino = request.query_params.get("a", "")
        if destino.startswith(("http://", "https://")):
            return RedirectResponse(destino, status_code=302)
    if ruta.endswith((".png", ".gif", ".jpg")):
        return Response(PIXEL, media_type="image/png", headers=comunes)
    return PlainTextResponse("ok", headers=comunes)


app = Starlette(routes=[
    *(Route(ruta, interfaz, methods=["GET"]) for ruta in PROPIOS),
    Route("/api/capturas", api_capturas, methods=["GET"]),
    Route("/api/borrar", api_borrar, methods=["POST"]),
    Route("/{resto:path}", capturar, methods=["GET", "POST", "PUT", "DELETE", "PATCH"]),
])
