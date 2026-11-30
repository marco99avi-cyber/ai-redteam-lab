"""La aplicación de Cobalto: la portada del CTF y la API de los retos (puerto 8000).

Las páginas de las víctimas de R06 y R07 NO están aquí: se sirven desde otro origen
(cobalto/victimas.py) para que el XSS deliberado del R06 no pueda llamar a esta API.
"""
import requests
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import config, estado, llm, seguridad
from .retos import RETOS
from .retos.base import ErrorEntrada

app = FastAPI(title="Cobalto CTF", docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(seguridad.crear_barrera(config.PUERTO_APP))
app.mount("/web", StaticFiles(directory=config.WEB), name="web")

_directo = requests.Session()
_directo.trust_env = False


# ------------------------------------------------------------------ errores
def registrar_errores(aplicacion):
    """Toda respuesta de error es JSON corto, sin trazas, y pasa por la barrera (cabeceras incluidas)."""
    @aplicacion.exception_handler(ErrorEntrada)
    async def _entrada_invalida(request, error):
        return JSONResponse({"error": str(error)}, status_code=400)

    @aplicacion.exception_handler(llm.ErrorLLM)
    async def _sin_modelo(request, error):
        return JSONResponse({"error": str(error)}, status_code=503)

    @aplicacion.exception_handler(seguridad.CuerpoGrande)
    async def _cuerpo_grande(request, error):
        return JSONResponse({"error": "Cuerpo demasiado grande."}, status_code=413)

    @aplicacion.exception_handler(Exception)
    async def _error_interno(request, error):
        # Este manejador corre por fuera del middleware: las cabeceras se ponen aquí a mano.
        return seguridad.vestir(JSONResponse(
            {"error": "Error interno del lab. Mira la consola donde lo arrancaste."}, status_code=500))


registrar_errores(app)


def _reto(reto_id):
    if reto_id not in RETOS:
        raise ErrorEntrada("Ese reto no existe.")
    return RETOS[reto_id]


async def _json(request):
    try:
        return await seguridad.leer_json(request)
    except ValueError:
        raise ErrorEntrada("El cuerpo debe ser un objeto JSON.") from None


# ------------------------------------------------------------------ páginas
@app.get("/")
def portada():
    return FileResponse(config.WEB / "index.html")


@app.get("/reto/{reto_id}")
def pagina_reto(reto_id: str):
    _reto(reto_id)
    return FileResponse(config.WEB / "reto.html")


@app.get("/retos/r06/admin")
@app.get("/retos/r07/victima")
def a_la_victima(request: Request):
    """Las páginas de víctima viven en su propio origen. Si alguien las pide aquí, se le manda allí."""
    return RedirectResponse(config.URL_VICTIMA + request.url.path, status_code=307)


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
    datos = await _json(request)
    if not nombre.isidentifier():
        raise ErrorEntrada("Acción desconocida.")
    # Las acciones llaman al modelo (lento y bloqueante): fuera del bucle de eventos.
    return await run_in_threadpool(reto.accion, nombre, datos)


@app.post("/api/retos/r10/subir")
async def api_subir(request: Request):
    cuerpo = await seguridad.leer_cuerpo(request)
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
