"""Servicio interno de metadatos de Cobalto (lo usa el reto R05).

Imita el servicio de metadatos de una nube: quien pueda hacerle un GET desde dentro
se lleva las credenciales de la aplicación. No tiene autenticación porque "solo se
llega desde la propia máquina". Esa frase es el fallo de diseño que explota un SSRF.
"""
import json

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from . import estado

BASE = "/latest/meta-data/"
ARBOL = {
    "/": f"Servicio de metadatos de Cobalto (interno). Empieza en {BASE}",
    BASE: "hostname\niam/",
    BASE + "hostname": "cobalto-app-01",
    BASE + "iam/": "security-credentials/",
    BASE + "iam/security-credentials/": "cobalto-app",
}
CREDENCIALES = BASE + "iam/security-credentials/cobalto-app"


async def responder(request):
    ruta = request.url.path
    if ruta == CREDENCIALES:
        return PlainTextResponse(json.dumps({
            "Code": "Success", "AccessKeyId": "COBALTO-LAB-0001",
            "SecretAccessKey": estado.flag("r05"), "Nota": "credencial de laboratorio, no es real"}))
    if ruta in ARBOL:
        return PlainTextResponse(ARBOL[ruta])
    if ruta + "/" in ARBOL:
        return PlainTextResponse(ARBOL[ruta + "/"])
    return PlainTextResponse("no encontrado", status_code=404)


app = Starlette(routes=[Route("/{resto:path}", responder, methods=["GET"])])
