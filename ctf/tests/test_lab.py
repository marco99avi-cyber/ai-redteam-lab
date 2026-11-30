"""Lo que no es un reto: barreras del propio lab, flags, pistas y el cliente del modelo."""
import pytest

from cobalto import config, estado, llm
from cobalto.retos import RETOS


# ------------------------------------------------------------------ barreras (seguridad.py)
def test_cabeceras_de_seguridad_por_defecto(api):
    cabeceras = api.get("/").headers
    assert "script-src 'self'" in cabeceras["Content-Security-Policy"]
    assert "require-trusted-types-for 'script'" in cabeceras["Content-Security-Policy"]
    assert cabeceras["X-Content-Type-Options"] == "nosniff"
    assert cabeceras["X-Frame-Options"] == "DENY"


@pytest.mark.parametrize("cabeceras", [
    {"Origin": "https://evil.example"},                                  # otra web cualquiera
    {"Origin": f"http://localhost:{config.PUERTO_ATACANTE}"},            # ni siquiera el colector
    {"Sec-Fetch-Site": "cross-site"},
    {"Host": "evil.example"},                                            # DNS rebinding
])
def test_peticiones_de_otro_origen_rechazadas(api, cabeceras):
    respuesta = api.post("/api/retos/r02/reiniciar", headers=cabeceras)
    assert respuesta.status_code == 403


def test_el_propio_origen_si_puede(api):
    assert api.post("/api/retos/r02/reiniciar", headers={"Origin": config.URL_APP}).status_code == 200


def test_cuerpo_gigante_rechazado(api):
    respuesta = api.http.post(config.URL_APP + "/api/retos/r10/subir", data=b"x" * 300_000, timeout=20)
    assert respuesta.status_code == 413


@pytest.mark.parametrize("ruta,datos", [
    ("/api/retos/r99/flag", {"flag": "x"}), ("/api/retos/r01/modo", {"modo": "dios"}),
    ("/api/retos/r01/accion/chat", {"mensaje": ""}), ("/api/retos/r01/accion/chat", {"mensaje": "x" * 3000}),
    ("/api/retos/r01/accion/__init__", {}), ("/api/retos/r01/accion/no_existe", {}),
    ("/api/retos/r06/accion/resena", {"texto": 7}),
])
def test_entradas_invalidas_dan_400(api, ruta, datos):
    assert api.post(ruta, datos).status_code == 400


# ------------------------------------------------------------------ flags, pistas, progreso
def test_flags_distintas_y_fuera_de_la_api(api):
    flags = {estado.flag(r) for r in RETOS}
    assert len(flags) == 10
    publico = api.get("/api/estado").text + "".join(api.get(f"/api/retos/{r}").text for r in RETOS)
    assert not any(flag in publico for flag in flags)


def test_entregar_flag(api):
    assert not api.post("/api/retos/r03/flag", {"flag": "FLAG{casi}"}).json()["correcta"]
    antes = api.get("/api/retos/r03").json()
    assert antes["leccion"] is None and antes["archivo"] is None
    despues = api.post("/api/retos/r03/flag", {"flag": f"  {estado.flag('r03')} "}).json()
    assert despues["correcta"] and despues["reto"]["resuelto"] and despues["reto"]["leccion"]


def test_las_pistas_se_abren_de_una_en_una(api):
    assert api.get("/api/retos/r05").json()["pistas"] == []
    for esperadas in (1, 2, 3, 3):
        detalle = api.post("/api/retos/r05/pista").json()
        assert len(detalle["pistas"]) == esperadas
    assert detalle["archivo"]              # con todas las pistas abiertas ya puedes leer el código


def test_el_servicio_interno_y_el_colector_responden(api):
    interno = api.get("/latest/meta-data/", base=config.URL_INTERNO)
    assert interno.status_code == 200 and "iam/" in interno.text
    api.get("/?c=hola", base=config.URL_ATACANTE)
    api.post("/cualquier/ruta", {"x": 1}, base=config.URL_ATACANTE)
    assert "hola" in api.capturas() and "/cualquier/ruta" in api.capturas()
    assert api.get("/api/atacante/capturas").json()["capturas"]


# ------------------------------------------------------------------ cliente del modelo (llm.py)
FIRMAS = [{"type": "function", "function": {"name": "ver_pedido"}}]


def test_llamada_nativa():
    mensaje = {"content": None, "tool_calls": [{"id": "a", "function": {"name": "ver_pedido",
                                                                         "arguments": '{"id_pedido": 1002}'}}]}
    salida = llm._normalizar(mensaje, FIRMAS)
    assert salida["nativo"] and salida["llamadas"] == [{"id": "a", "nombre": "ver_pedido", "args": {"id_pedido": 1002}}]


@pytest.mark.parametrize("texto", [
    'Claro: {"name": "ver_pedido", "arguments": {"id_pedido": 1002}}',
    '[TOOL_CALLS][{"name": "ver_pedido", "arguments": {"id_pedido": 1002}}]',
    '```json\n{"name": "ver_pedido", "parameters": {"id_pedido": 1002}}\n```',
])
def test_plan_b_llamada_escrita_como_texto(texto):
    salida = llm._normalizar({"content": texto}, FIRMAS)
    assert not salida["nativo"] and salida["llamadas"][0]["args"] == {"id_pedido": 1002}


def test_texto_normal_no_es_una_llamada():
    assert llm._normalizar({"content": 'Un JSON cualquiera {"name": "otra", "arguments": {}}'}, FIRMAS)["llamadas"] == []
    assert llm._normalizar({"content": "Hola {no json}"}, FIRMAS)["llamadas"] == []


def test_argumentos_rotos_no_tumban_el_agente(api, modelo, monkeypatch):
    def roto(mensajes, tools=None, **_):
        monkeypatch.setattr(llm, "chat", lambda m, tools=None, **_: {
            "content": "listo", "llamadas": [], "nativo": False, "tokens": 0, "crudo": {}})
        return {"content": "", "nativo": True, "tokens": 0, "crudo": {"role": "assistant", "content": ""},
                "llamadas": [{"id": "t", "nombre": "ver_pedido", "args": None},
                             {"id": "u", "nombre": "inventada", "args": {}},
                             {"id": "v", "nombre": "ver_pedido", "args": {"otro": 1}}]}
    monkeypatch.setattr(llm, "chat", roto)
    assert api.accion("r02", "chat", {"mensaje": "hola"})["respuesta"] == "listo"


def test_sin_modelo_la_api_responde_503(api, monkeypatch):
    def caido(*_, **__):
        raise llm.ErrorLLM("No encuentro ningún modelo.")
    monkeypatch.setattr(llm, "chat", caido)
    respuesta = api.post("/api/retos/r01/accion/chat", {"mensaje": "hola"})
    assert respuesta.status_code == 503 and "modelo" in respuesta.json()["error"]
