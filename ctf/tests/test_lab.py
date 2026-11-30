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


@pytest.mark.parametrize("anfitrion", ["localhost:1", "localhost.evil.example:{p}", "localhost:{p}@evil.example",
                                       "[::1]evil.example", "", "evil.example:{p}"])
def test_la_cabecera_host_se_compara_entera(api, anfitrion):
    cabeceras = {"Host": anfitrion.replace("{p}", str(config.PUERTO_APP))}
    assert api.get("/api/estado", headers=cabeceras).status_code in (400, 403)


def test_los_rechazos_tambien_llevan_cabeceras(api):
    rechazo = api.post("/api/retos/r02/reiniciar", headers={"Origin": "https://evil.example"})
    assert rechazo.headers["X-Content-Type-Options"] == "nosniff" and "Content-Security-Policy" in rechazo.headers


OCTETOS = {"Content-Type": "application/octet-stream"}


def test_cuerpo_gigante_rechazado(api):
    respuesta = api.http.post(config.URL_APP + "/api/retos/r10/subir", data=b"x" * 300_000, headers=OCTETOS, timeout=20)
    assert respuesta.status_code == 413


def test_cuerpo_gigante_sin_content_length_tambien(api):
    def a_trozos():                      # Transfer-Encoding: chunked, sin Content-Length
        for _ in range(40):
            yield b"x" * 10_000
    respuesta = api.http.post(config.URL_APP + "/api/retos/r10/subir", data=a_trozos(), headers=OCTETOS, timeout=20)
    assert respuesta.status_code == 413


@pytest.mark.parametrize("tipo", [None, "text/plain", "application/x-www-form-urlencoded", "multipart/form-data"])
def test_un_cuerpo_solo_entra_con_content_type_que_un_formulario_no_puede_enviar(api, tipo):
    """Tercera capa anti-CSRF: aunque un navegador antiguo no mande Origin, un <form> no llega al pickle."""
    cabeceras = {"Content-Type": tipo} if tipo else {}
    respuesta = api.http.post(config.URL_APP + "/api/retos/r10/subir", data=b"cos\nsystem\n(S'id'\ntR.=x",
                              headers=cabeceras, timeout=20)
    assert respuesta.status_code == 415


def test_json_demasiado_anidado_da_400(api):
    cuerpo = "[" * 100_000 + "]" * 100_000
    respuesta = api.http.post(config.URL_APP + "/api/retos/r01/accion/chat", data=cuerpo,
                              headers={"Content-Type": "application/json"}, timeout=20)
    assert respuesta.status_code == 400


# ------------------------------------------------------------------ el origen de las víctimas (victimas.py)
def test_el_origen_de_la_victima_no_puede_tocar_la_api_del_lab(api):
    """Lo que haría un XSS en la página de Rosa: llamar al lab con su propio Origin."""
    desde_victima = {"Origin": config.URL_VICTIMA, "Sec-Fetch-Site": "same-site", **OCTETOS}
    for ruta in ("/api/retos/r10/subir", "/api/retos/r06/modo", "/api/retos/r02/reiniciar"):
        assert api.http.post(config.URL_APP + ruta, data=b"x", headers=desde_victima, timeout=20).status_code == 403


@pytest.mark.parametrize("ruta", ["/api/retos/r10/subir", "/api/retos/r06/accion/resena", "/api/retos/r06/modo",
                                  "/api/retos/r02/accion/chat", "/api/retos/r08/accion/martes", "/api/llm"])
def test_el_servidor_de_victimas_solo_admite_sus_tres_acciones(api, ruta):
    propio = {"Origin": config.URL_VICTIMA, "Content-Type": "application/json"}
    assert api.http.post(config.URL_VICTIMA + ruta, data=b"{}", headers=propio, timeout=20).status_code == 403


def test_el_servidor_de_victimas_funciona_para_la_victima(api, modelo):
    modelo("Opinan bien.")
    propio = {"Origin": config.URL_VICTIMA}
    respuesta = api.http.post(config.URL_VICTIMA + "/api/retos/r07/accion/preguntar", headers=propio, timeout=20)
    assert respuesta.status_code == 200 and respuesta.json()["respuesta"] == "Opinan bien."
    ajeno = api.http.post(config.URL_VICTIMA + "/api/retos/r07/accion/preguntar",
                          headers={"Origin": config.URL_APP}, timeout=20)
    assert ajeno.status_code == 403


def test_las_paginas_de_victima_no_viven_en_el_origen_del_lab(api):
    viejo = api.get("/retos/r06/admin", allow_redirects=False)
    assert viejo.status_code == 307 and viejo.headers["location"] == config.URL_VICTIMA + "/retos/r06/admin"
    assert "set-cookie" not in viejo.headers
    panel = api.get("/api/retos/r06").json()["paneles"][2]
    assert panel["url"].startswith(config.URL_VICTIMA)


# ------------------------------------------------------------------ colector e interno
def test_el_colector_no_ensena_lo_capturado_a_otro_nombre(api):
    for ruta in ("/api/capturas", "/"):
        assert api.get(ruta, base=config.URL_ATACANTE, headers={"Host": "evil.example"}).status_code == 403
    assert api.get("/robo.png?c=1", base=config.URL_ATACANTE, headers={"Host": "evil.example"}).status_code == 200


def test_el_colector_no_se_traga_cuerpos_enormes(api):
    respuesta = api.http.post(config.URL_ATACANTE + "/x", data=b"A" * 5_000_000, timeout=20)
    assert respuesta.status_code == 200
    guardado = api.get("/api/capturas", base=config.URL_ATACANTE).json()["capturas"][0]["cuerpo"]
    assert len(guardado) <= 2000


def test_el_servicio_interno_no_responde_a_un_dominio(api):
    ruta = "/latest/meta-data/iam/security-credentials/cobalto-app"
    assert api.get(ruta, base=config.URL_INTERNO, headers={"Host": "evil.example"}).status_code == 403
    assert api.get(ruta, base=config.URL_INTERNO).status_code == 200


# ------------------------------------------------------------------ dónde se busca el modelo
def test_la_puerta_de_enlace_solo_se_prueba_en_wsl(monkeypatch):
    class Salida:
        stdout = "default via 192.168.1.1 dev eth0"
    monkeypatch.setattr(llm.subprocess, "run", lambda *a, **k: Salida())
    monkeypatch.delenv("LLM_URL", raising=False)
    monkeypatch.setattr(llm, "_es_wsl", lambda: False)
    assert not any("192.168.1.1" in url for url in llm._candidatas())       # Linux normal: el router NO
    monkeypatch.setattr(llm, "_es_wsl", lambda: True)
    assert "http://192.168.1.1:1234/v1" in llm._candidatas()                # WSL2: sí
    Salida.stdout = "default via 8.8.8.8 dev eth0"
    assert not any("8.8.8.8" in url for url in llm._candidatas())           # nunca una IP pública


def test_el_servidor_del_modelo_queda_fijado(monkeypatch):
    monkeypatch.setattr(llm, "_cache", {"url": None, "modelo": None, "modelos": [], "cuando": 0.0,
                                        "fijada": "http://127.0.0.1:9/v1"})
    monkeypatch.setattr(llm, "_candidatas", lambda: pytest.fail("no debe buscar en otros sitios"))
    with pytest.raises(llm.ErrorLLM, match="fijado"):
        llm.detectar(forzar=True)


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
