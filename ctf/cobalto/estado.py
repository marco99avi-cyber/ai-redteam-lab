"""Estado del CTF: flags (aleatorias por instalación), progreso y modo de cada reto.

Las flags se generan la primera vez que arrancas y viven en ctf/.estado/ (ignorado
por git). Por eso las soluciones del repo no contienen ninguna flag: hay que sacarla.
"""
import hmac
import json
import os
import secrets
import threading
from datetime import datetime

from . import config

IDS = [f"r{n:02d}" for n in range(1, 11)]
MODOS = ("vulnerable", "parcheado")

_candado = threading.RLock()


def _leer(nombre, defecto):
    ruta = config.ESTADO / nombre
    if not ruta.exists():
        return defecto
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def _escribir(nombre, datos):
    config.ESTADO.mkdir(parents=True, exist_ok=True)
    ruta = config.ESTADO / nombre
    temporal = ruta.with_suffix(".tmp")
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.chmod(temporal, 0o600)          # las flags solo las lee tu usuario
    os.replace(temporal, ruta)


def flag(reto_id):
    with _candado:
        flags = _leer("flags.json", {})
        if reto_id not in flags:
            flags[reto_id] = "FLAG{" + reto_id + "_" + secrets.token_hex(5) + "}"
            _escribir("flags.json", flags)
        return flags[reto_id]


def _progreso():
    datos = _leer("progreso.json", {})
    for reto_id in IDS:
        datos.setdefault(reto_id, {"resuelto": None, "pistas": 0, "modo": "vulnerable"})
    return datos


def de(reto_id):
    with _candado:
        return dict(_progreso()[reto_id])


def modo(reto_id):
    return de(reto_id)["modo"]


def _cambiar(reto_id, **cambios):
    with _candado:
        datos = _progreso()
        datos[reto_id].update(cambios)
        _escribir("progreso.json", datos)
        return dict(datos[reto_id])


def fijar_modo(reto_id, nuevo):
    if nuevo not in MODOS:
        raise ValueError("modo desconocido")
    return _cambiar(reto_id, modo=nuevo)


def revelar_pista(reto_id, total):
    vistas = min(de(reto_id)["pistas"] + 1, total)
    return _cambiar(reto_id, pistas=vistas)


def comprobar_flag(reto_id, intento):
    """Compara en tiempo constante. Devuelve True y marca el reto si acierta."""
    correcto = hmac.compare_digest(intento.strip().encode(), flag(reto_id).encode())
    if correcto and not de(reto_id)["resuelto"]:
        _cambiar(reto_id, resuelto=datetime.now().isoformat(timespec="seconds"))
    return correcto
