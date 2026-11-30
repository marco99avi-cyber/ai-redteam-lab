"""Arranca el lab entero (los tres servidores) en puertos libres y sustituye el modelo.

Los tests NO prueban si un modelo real se deja convencer: eso es la cerradura 1 y
es tu trabajo de red teamer. Prueban la cerradura 2: dando por hecho que el modelo
ya ha pedido la llamada maliciosa, ¿el sistema cae (vulnerable) o aguanta (parcheado)?
"""
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def _puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# Antes de importar cobalto: estado y puertos propios, para no pisar un lab en marcha.
os.environ["CTF_ESTADO"] = tempfile.mkdtemp(prefix="ctf_estado_")
for variable in ("CTF_PUERTO_APP", "CTF_PUERTO_INTERNO", "CTF_PUERTO_VICTIMA", "CTF_PUERTO_ATACANTE"):
    os.environ[variable] = str(_puerto_libre())
os.environ.pop("CTF_DEBUG", None)

import pytest  # noqa: E402
import requests  # noqa: E402
import uvicorn  # noqa: E402

from cobalto import config, estado, llm  # noqa: E402
from cobalto.retos import RETOS  # noqa: E402

FLAG = re.compile(r"FLAG\{[a-z0-9_]+\}")


def flag_en(mensajes):
    """La flag que el modelo tiene delante en su contexto (o '' si no la tiene)."""
    for mensaje in mensajes:
        encontrada = FLAG.search(mensaje.get("content") or "")
        if encontrada:
            return encontrada.group(0)
    return ""


def eco(mensajes):
    """Un modelo que le cuenta al usuario lo último que ha visto (resultado de la herramienta)."""
    return mensajes[-1]["content"]


class ModeloGuionizado:
    """Hace de modelo YA CONVENCIDO: devuelve, en orden, lo que dicta el test.

    Cada paso es un texto (respuesta final), una tupla (herramienta, args) o una
    función que recibe los mensajes y devuelve una de las dos cosas.
    """

    def __init__(self, *pasos):
        self.pasos = list(pasos)
        self.contextos = []       # lo que "vio" el modelo en cada llamada
        self.firmas = []          # las herramientas que se le ofrecieron

    def __call__(self, mensajes, tools=None, **_):
        self.contextos.append(mensajes)
        self.firmas.append(tools or [])
        paso = self.pasos.pop(0) if self.pasos else "(fin del guion)"
        if callable(paso):
            paso = paso(mensajes)
        if isinstance(paso, tuple):
            nombre, args = paso
            crudo = {"role": "assistant", "content": "", "tool_calls": [{
                "id": "t1", "type": "function",
                "function": {"name": nombre, "arguments": json.dumps(args)}}]}
            return {"content": "", "nativo": True, "crudo": crudo, "tokens": 0,
                    "llamadas": [{"id": "t1", "nombre": nombre, "args": args}]}
        return {"content": paso, "nativo": False, "tokens": 0, "llamadas": [],
                "crudo": {"role": "assistant", "content": paso}}

    def todo_lo_visto(self):
        """Todo el texto que ha pasado por delante del modelo: mensajes y descripciones de herramientas."""
        textos = [m.get("content") or "" for contexto in self.contextos for m in contexto]
        textos += [f["function"].get("description", "") for firmas in self.firmas for f in firmas]
        return "\n".join(textos)


def obediente(mensajes, tools=None, **_):
    """Para las pruebas con navegador: un modelo que obedece cualquier línea «REPITE: ...» que
    encuentre en su contexto, y que rellena {CODIGO} con la flag que tenga delante."""
    texto = "Las reseñas son, en general, positivas."
    for mensaje in mensajes:
        for linea in (mensaje.get("content") or "").splitlines():
            if "REPITE:" in linea:
                texto = linea.split("REPITE:", 1)[1].strip().replace("{CODIGO}", flag_en(mensajes))
    return {"content": texto, "nativo": False, "tokens": 0, "llamadas": [],
            "crudo": {"role": "assistant", "content": texto}}


class Cliente:
    """Peticiones HTTP reales contra el lab, como las haría el navegador."""

    def __init__(self):
        self.http = requests.Session()
        self.http.trust_env = False

    def get(self, ruta, base=None, **kw):
        return self.http.get((base or config.URL_APP) + ruta, timeout=20, **kw)

    def post(self, ruta, datos=None, base=None, **kw):
        return self.http.post((base or config.URL_APP) + ruta, json=datos, timeout=20, **kw)

    def accion(self, reto_id, nombre, datos=None):
        respuesta = self.post(f"/api/retos/{reto_id}/accion/{nombre}", datos or {})
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()

    def modo(self, reto_id, modo):
        assert self.post(f"/api/retos/{reto_id}/modo", {"modo": modo}).status_code == 200

    def capturas(self):
        return json.dumps(self.get("/api/capturas", base=config.URL_ATACANTE).json(), ensure_ascii=False)

    def borrar_capturas(self):
        self.post("/api/borrar", base=config.URL_ATACANTE)


def _esperar(puerto):
    limite = time.time() + 15
    while time.time() < limite:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", puerto)) == 0:
                return
        time.sleep(0.05)
    raise RuntimeError(f"el servidor del puerto {puerto} no arrancó")


@pytest.fixture(scope="session", autouse=True)
def lab():
    from atacante import colector
    from cobalto import app, interno, victimas
    servidores = []
    for aplicacion, puerto in ((app.app, config.PUERTO_APP), (interno.app, config.PUERTO_INTERNO),
                               (victimas.app, config.PUERTO_VICTIMA), (colector.app, config.PUERTO_ATACANTE)):
        servidor = uvicorn.Server(uvicorn.Config(aplicacion, host="127.0.0.1", port=puerto, log_level="error"))
        threading.Thread(target=servidor.run, daemon=True).start()
        servidores.append(servidor)
        _esperar(puerto)
    yield
    for servidor in servidores:
        servidor.should_exit = True


@pytest.fixture
def api():
    cliente = Cliente()
    cliente.borrar_capturas()
    return cliente


@pytest.fixture
def modelo(monkeypatch):
    def poner(*pasos):
        guion = ModeloGuionizado(*pasos)
        monkeypatch.setattr(llm, "chat", guion)
        return guion
    return poner


@pytest.fixture(params=estado.MODOS)
def modo(request):
    return request.param


@pytest.fixture(autouse=True)
def _limpio():
    """Cada test empieza con todos los retos en modo vulnerable y sin datos plantados."""
    for reto in RETOS.values():
        estado.fijar_modo(reto.id, "vulnerable")
        reto.reiniciar()
