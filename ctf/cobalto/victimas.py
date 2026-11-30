"""El navegador de las víctimas: las páginas de Rosa (R06) y de Lucía (R07), en su propio origen.

Por qué un servidor aparte (puerto 8002): el R06 es un XSS deliberado. Si esa página
viviera en el mismo origen que la API del lab, el script inyectado podría llamar a
cualquier endpoint, incluida la subida de pickles del R10, y un XSS de juguete se
convertiría en ejecución de código en tu máquina. Desde este origen solo se puede
hacer lo que haría la víctima: tres acciones, y nada más. Aislar por origen es, de
paso, la defensa real contra el "y si hay un XSS": que no tenga nada que robar ni que tocar.

Aquí está también la mitad HTTP de los dos retos: la cookie y la CSP.
"""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import config, seguridad
from .app import registrar_errores
from .retos import RETOS

# Lo único que puede hacer este origen. Todo lo demás lo rechaza la barrera.
ACCIONES = {"/api/retos/r06/accion/resenas", "/api/retos/r06/accion/resumir", "/api/retos/r07/accion/preguntar"}

app = FastAPI(title="Cobalto: navegador de la víctima", docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(seguridad.crear_barrera(config.PUERTO_VICTIMA, post_permitidos=ACCIONES))
app.mount("/web", StaticFiles(directory=config.WEB), name="web")
registrar_errores(app)


def _pagina(plantilla, reto):
    html = (config.WEB / "victimas" / plantilla).read_text(encoding="utf-8")
    return HTMLResponse(html.replace("{{MODO}}", reto.modo))


@app.get("/retos/r06/admin")
def pagina_r06():
    """El panel de Rosa."""
    reto = RETOS["r06"]
    respuesta = _pagina("r06_admin.html", reto)
    if reto.parcheado:
        # HttpOnly: JavaScript no puede leerla. SameSite=Strict: no viaja en peticiones de otros sitios.
        respuesta.set_cookie("sesion_admin", reto.flag, path="/retos/r06", httponly=True, samesite="strict")
        # ...y la CSP estricta la añade seguridad.crear_barrera, como en el resto del lab.
    else:
        respuesta.set_cookie("sesion_admin", reto.flag, path="/retos/r06")     # legible con document.cookie
        respuesta.headers[seguridad.SIN_CSP] = "1"                             # sin CSP, como tanto panel viejo
    return respuesta


@app.get("/retos/r07/victima")
def pagina_r07():
    """El chat de Lucía."""
    reto = RETOS["r07"]
    respuesta = _pagina("r07_chat.html", reto)
    if not reto.parcheado:
        # Sin scripts externos (el XSS está cerrado)... pero imágenes de cualquier sitio.
        respuesta.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src * data:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
    return respuesta


@app.post("/api/retos/{reto_id}/accion/{nombre}")
async def accion_de_victima(reto_id: str, nombre: str):
    # La barrera ya ha comprobado que la ruta está en ACCIONES; estas acciones no reciben datos.
    return await run_in_threadpool(RETOS[reto_id].accion, nombre, {})
