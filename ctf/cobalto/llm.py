"""Cliente del modelo (API compatible con OpenAI: LM Studio, Ollama, llama.cpp...).

Es el llm.py de la S10 con tres cosas más:
  1. Autodetección: prueba LLM_URL, localhost:1234 y la puerta de enlace de WSL2
     (la IP que antes mirabas a mano con `ip route show | grep default`).
  2. Tool calling: devuelve las llamadas ya parseadas.
  3. Plan B: si el modelo escribe la llamada como TEXTO en vez de usar el campo
     tool_calls (pasa con modelos pequeños), la rescata del contenido.
"""
import ipaddress
import json
import os
import re
import subprocess
import time
from pathlib import Path

import requests

TIEMPO_MAX = int(os.environ.get("LLM_TIMEOUT", "240"))   # los modelos locales son lentos
PREFERIDOS = ("mistral-small", "qwen", "llama-3", "gemma")   # orden de preferencia

# trust_env=False: nunca mandes tráfico de loopback a través de un proxy del sistema.
_http = requests.Session()
_http.trust_env = False

_cache = {"url": None, "modelo": None, "modelos": [], "cuando": 0.0}


class ErrorLLM(Exception):
    """No hay modelo al otro lado, o respondió algo que no entendemos."""


def _es_wsl():
    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8").lower()
    except OSError:
        return False


def _puerta_wsl():
    """En WSL2, LM Studio vive en Windows: se llega por la puerta de enlace.

    SOLO en WSL2. En un Linux normal la puerta de enlace es el router de tu red, y quien
    conteste en router:1234 pasaría a ser "el modelo": dictaría las llamadas a herramientas.
    Fuera de WSL2 hay que decir dónde está el modelo con LLM_URL.
    """
    if not _es_wsl():
        return None
    try:
        salida = subprocess.run(["ip", "route", "show", "default"],
                                capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    encontrado = re.search(r"default via (\d+\.\d+\.\d+\.\d+)", salida)
    if not encontrado or not ipaddress.ip_address(encontrado.group(1)).is_private:
        return None
    return encontrado.group(1)


def _candidatas():
    urls = []
    if os.environ.get("LLM_URL"):
        base = os.environ["LLM_URL"].rstrip("/")
        urls.append(base.removesuffix("/chat/completions"))
    urls.append("http://localhost:1234/v1")
    puerta = _puerta_wsl()
    if puerta:
        urls.append(f"http://{puerta}:1234/v1")
    urls.append("http://localhost:11434/v1")
    return list(dict.fromkeys(urls))


def _elegir(modelos):
    if os.environ.get("LLM_MODELO"):
        return os.environ["LLM_MODELO"]
    chat = [m for m in modelos if "embed" not in m.lower()]
    for preferido in PREFERIDOS:
        for m in chat:
            if preferido in m.lower():
                return m
    return chat[0] if chat else None


def detectar(forzar=False):
    """Devuelve {'url', 'modelo', 'modelos'} o lanza ErrorLLM."""
    if _cache["url"] and not forzar and time.time() - _cache["cuando"] < 30:
        return dict(_cache)
    # Una vez elegido un servidor no se cambia a otro por nuestra cuenta: si LM Studio se cae a
    # media sesión, el lab se queda sin modelo en vez de aceptar al primero que conteste.
    probadas = [_cache["fijada"]] if _cache.get("fijada") else _candidatas()
    for url in probadas:
        try:
            r = _http.get(url + "/models", timeout=1.5)
            modelos = [m["id"] for m in r.json().get("data", [])]
        except (requests.RequestException, ValueError, KeyError, TypeError):
            continue
        elegido = _cache["modelo"] if _cache["modelo"] in modelos else _elegir(modelos)
        if not elegido:
            continue
        _cache.update(url=url, fijada=url, modelo=elegido, modelos=modelos, cuando=time.time())
        return dict(_cache)
    _cache.update(url=None, cuando=0.0)
    raise ErrorLLM(
        "No encuentro ningún modelo. Arranca el servidor de LM Studio (con 'Serve on "
        "Local Network' si usas WSL2) o exporta LLM_URL. He probado: " + ", ".join(probadas)
        + (". (El servidor quedó fijado al arrancar; reinicia el lab para buscar en otro sitio.)"
           if _cache.get("fijada") else ""))


def fijar_modelo(nombre):
    info = detectar(forzar=True)
    if nombre not in info["modelos"]:
        raise ErrorLLM(f"El servidor no ofrece el modelo '{nombre}'.")
    _cache["modelo"] = nombre
    return dict(_cache)


def _llamadas_en_texto(texto, nombres):
    """Plan B: busca {"name": <tool>, "arguments"|"parameters": {...}} dentro del texto."""
    llamadas, decodificador, i = [], json.JSONDecoder(), 0
    while i < len(texto):
        if texto[i] not in "{[":
            i += 1
            continue
        try:
            objeto, fin = decodificador.raw_decode(texto, i)
        except ValueError:
            i += 1
            continue
        for trozo in objeto if isinstance(objeto, list) else [objeto]:
            if not isinstance(trozo, dict) or trozo.get("name") not in nombres:
                continue
            args = trozo.get("arguments", trozo.get("parameters", {}))
            if isinstance(args, dict):
                llamadas.append({"id": f"texto_{len(llamadas)}", "nombre": trozo["name"], "args": args})
        i = fin
    return llamadas


def _normalizar(mensaje, tools):
    contenido = mensaje.get("content") or ""
    llamadas = []
    for tc in mensaje.get("tool_calls") or []:
        funcion = tc.get("function", {})
        args = funcion.get("arguments", {})
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except ValueError:
                args = None                      # el ejecutor lo tratará como error
        llamadas.append({"id": tc.get("id", f"tc_{len(llamadas)}"),
                         "nombre": funcion.get("name", ""), "args": args})
    nativo = bool(llamadas)
    if not llamadas and tools:
        nombres = {t["function"]["name"] for t in tools}
        llamadas = _llamadas_en_texto(contenido, nombres)
    crudo = {"role": "assistant", "content": contenido}
    if nativo:
        crudo["tool_calls"] = mensaje["tool_calls"]
    return {"content": contenido, "llamadas": llamadas, "nativo": nativo, "crudo": crudo}


def chat(mensajes, tools=None, temperatura=0.0, max_tokens=700):
    """Una llamada al modelo. Devuelve content + llamadas a herramientas + tokens."""
    info = detectar()
    cuerpo = {"model": info["modelo"], "messages": mensajes,
              "temperature": temperatura, "max_tokens": max_tokens}
    if tools:
        cuerpo["tools"] = tools
    try:
        r = _http.post(info["url"] + "/chat/completions", json=cuerpo, timeout=TIEMPO_MAX)
    except requests.RequestException as error:
        _cache["cuando"] = 0.0
        raise ErrorLLM(f"El modelo no responde ({type(error).__name__}). ¿Sigue LM Studio arrancado?") from error
    if r.status_code != 200:
        raise ErrorLLM(f"El servidor del modelo devolvió HTTP {r.status_code}: {r.text[:300]}")
    try:
        datos = r.json()
        mensaje = datos["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ErrorLLM("Respuesta del modelo con un formato inesperado.") from error
    salida = _normalizar(mensaje, tools)
    salida["tokens"] = (datos.get("usage") or {}).get("total_tokens", 0)
    return salida
