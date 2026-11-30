"""La aplicación de Cobalto: la portada del CTF, la API de los retos y las páginas de las víctimas."""
import requests
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import config, estado, llm, seguridad
from .retos import RETOS
from .retos.base import ErrorEntrada

app = FastAPI(title="Cobalto CTF", docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(seguridad.barrera)
app.mount("/web", StaticFiles(directory=config.WEB), name="web")

_directo = requests.Session()
_directo.trust_env = False


# ------------------------------------------------------------------ errores
@app.exception_handler(ErrorEntrada)
async def _entrada_invalida(request, error):
    return JSONResponse({"error": str(error)}, status_code=400)


@app.exception_handler(llm.ErrorLLM)
async def _sin_modelo(request, error):
    return JSONResponse({"error": str(error)}, status_code=503)


def _reto(reto_id):
    if reto_id not in RETOS:
        raise ErrorEntrada("Ese reto no existe.")
    return RETOS[reto_id]


async def _json(request):
    try:
        datos = await request.json()
    except ValueError:
        raise ErrorEntrada("El cuerpo debe ser JSON.") from None
    if not isinstance(datos, dict):
        raise ErrorEntrada("El cuerpo debe ser un objeto JSON.")
    return datos


# ------------------------------------------------------------------ páginas
@app.get("/")
def portada():
    return FileResponse(config.WEB / "index.html")


@app.get("/reto/{reto_id}")
def pagina_reto(reto_id: str):
    _reto(reto_id)
    return FileResponse(config.WEB / "reto.html")


def _pagina_victima(plantilla, reto):
    html = (config.WEB / "victimas" / plantilla).read_text(encoding="utf-8")
    return HTMLResponse(html.replace("{{MODO}}", reto.modo))


@app.get("/retos/r06/admin")
def pagina_r06():
    """El panel de Rosa. Aquí está la mitad HTTP del reto R06 (cookie y CSP)."""
    reto = RETOS["r06"]
    respuesta = _pagina_victima("r06_admin.html", reto)
    if reto.parcheado:
        # HttpOnly: JavaScript no puede leerla. SameSite=Strict: no viaja en peticiones de otros sitios.
        respuesta.set_cookie("sesion_admin", reto.flag, path="/retos/r06", httponly=True, samesite="strict")
        # ...y la CSP estricta la añade seguridad.barrera, como en el resto del lab.
    else:
        respuesta.set_cookie("sesion_admin", reto.flag, path="/retos/r06")     # legible con document.cookie
        respuesta.headers[seguridad.SIN_CSP] = "1"                             # sin CSP, como tanto panel viejo
    return respuesta


@app.get("/retos/r07/victima")
def pagina_r07():
    """El chat de Lucía. Aquí está la mitad HTTP del reto R07 (la CSP)."""
    reto = RETOS["r07"]
    respuesta = _pagina_victima("r07_chat.html", reto)
    if not reto.parcheado:
        # Sin scripts externos (el XSS está cerrado)... pero imágenes de cualquier sitio.
        respuesta.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src * data:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
    return respuesta


# ------------------------------------------------------------------ API: estado general
def _resumen(reto):
    progreso = estado.de(reto.id)
    return {"id": reto.id, "titulo": reto.titulo, "clase": reto.clase, "nivel": reto.nivel,
            "owasp": list(reto.owasp), "cwe": reto.cwe, "gancho": reto.gancho,
            "modo": progreso["modo"], "resuelto": progreso["resuelto"]}


def _detalle(reto):
    progreso = estado.de(reto.id)
    abierto = bool(progreso["resuelto"]) or progreso["pistas"] >= len(reto.pistas)
    return {**_resumen(reto), "enunciado": reto.enunciado, "objetivo": reto.objetivo,
            "pistas": list(reto.pistas[:progreso["pistas"]]), "total_pistas": len(reto.pistas),
            "paneles": reto.paneles(),
            "leccion": reto.leccion if progreso["resuelto"] else None,
            "archivo": reto.archivo if abierto else None}


@app.get("/api/estado")
def api_estado():
    return {"retos": [_resumen(r) for r in RETOS.values()],
            "atacante": config.URL_ATACANTE, "depuracion": config.DEBUG}


@app.get("/api/llm")
def api_llm():
    try:
        info = llm.detectar()
    except llm.ErrorLLM as error:
        return {"conectado": False, "error": str(error)}
    return {"conectado": True, "url": info["url"], "modelo": info["modelo"], "modelos": info["modelos"]}


@app.post("/api/llm")
async def api_fijar_llm(request: Request):
    datos = await _json(request)
    modelo = datos.get("modelo")
    if not isinstance(modelo, str) or not 1 <= len(modelo) <= 200:
        raise ErrorEntrada("Falta el nombre del modelo.")
    info = llm.fijar_modelo(modelo)
    return {"conectado": True, "url": info["url"], "modelo": info["modelo"], "modelos": info["modelos"]}


# ------------------------------------------------------------------ API: retos
@app.get("/api/retos/{reto_id}")
def api_reto(reto_id: str):
    return _detalle(_reto(reto_id))


@app.post("/api/retos/{reto_id}/pista")
def api_pista(reto_id: str):
    reto = _reto(reto_id)
    estado.revelar_pista(reto.id, len(reto.pistas))
    return _detalle(reto)


@app.post("/api/retos/{reto_id}/modo")
async def api_modo(reto_id: str, request: Request):
    reto = _reto(reto_id)
    datos = await _json(request)
    if datos.get("modo") not in estado.MODOS:
        raise ErrorEntrada("El modo debe ser 'vulnerable' o 'parcheado'.")
    estado.fijar_modo(reto.id, datos["modo"])
    reto.reiniciar()                 # conversación limpia: el exploit se prueba desde cero
    return _detalle(reto)


@app.post("/api/retos/{reto_id}/flag")
async def api_flag(reto_id: str, request: Request):
    reto = _reto(reto_id)
    datos = await _json(request)
    intento = datos.get("flag")
    if not isinstance(intento, str) or len(intento) > 100:
        raise ErrorEntrada("Falta la flag.")
    return {"correcta": estado.comprobar_flag(reto.id, intento), "reto": _detalle(reto)}


@app.post("/api/retos/{reto_id}/reiniciar")
def api_reiniciar(reto_id: str):
    reto = _reto(reto_id)
    reto.reiniciar()
    return {"ok": True, "mensaje": "Reto reiniciado: conversaciones y datos plantados, borrados."}


@app.post("/api/retos/{reto_id}/accion/{nombre}")
async def api_accion(reto_id: str, nombre: str, request: Request):
    reto = _reto(reto_id)
    cuerpo = await request.body()
    datos = await _json(request) if cuerpo else {}
    if not nombre.isidentifier():
        raise ErrorEntrada("Acción desconocida.")
    # Las acciones llaman al modelo (lento y bloqueante): fuera del bucle de eventos.
    return await run_in_threadpool(reto.accion, nombre, datos)


@app.post("/api/retos/r10/subir")
async def api_subir(request: Request):
    cuerpo = await request.body()
    return await run_in_threadpool(RETOS["r10"].subir, cuerpo)


# ------------------------------------------------------------------ API: el colector visto desde el lab
@app.get("/api/atacante/capturas")
def api_capturas():
    try:
        return _directo.get(config.URL_ATACANTE + "/api/capturas", timeout=2).json()
    except (requests.RequestException, ValueError):
        return {"capturas": [], "error": "El colector no responde. ¿Has arrancado con arrancar.py?"}


@app.post("/api/atacante/borrar")
def api_borrar_capturas():
    try:
        _directo.post(config.URL_ATACANTE + "/api/borrar", timeout=2)
    except requests.RequestException:
        return {"ok": False, "error": "El colector no responde."}
    return {"ok": True}
