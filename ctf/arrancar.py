#!/usr/bin/env python3
"""Arranca el lab entero con un solo comando:   python3 arrancar.py

  Cobalto (el lab)            http://localhost:8000
  Metadatos internos (R05)    127.0.0.1:8001   <- "red interna": no lo toques a mano
  Navegador de las víctimas   http://localhost:8002   (R06 y R07, en otro origen)
  Colector (tu servidor)      http://localhost:9000

Todo escucha solo en loopback. Es vulnerable a propósito: no lo expongas a la red.
"""
import asyncio
import contextlib
import shutil
import sys

import uvicorn

from cobalto import config, llm


def _servidor(aplicacion, puerto):
    return uvicorn.Server(uvicorn.Config(aplicacion, host=config.ANFITRION, port=puerto,
                                         log_level="warning", access_log=False))


async def _servir():
    servidores = [_servidor("cobalto.app:app", config.PUERTO_APP),
                  _servidor("cobalto.interno:app", config.PUERTO_INTERNO),
                  _servidor("cobalto.victimas:app", config.PUERTO_VICTIMA),
                  _servidor("atacante.colector:app", config.PUERTO_ATACANTE)]
    tareas = [asyncio.create_task(s.serve()) for s in servidores]
    try:
        # Si uno cae (puerto ocupado, Ctrl+C), paramos todos.
        await asyncio.wait(tareas, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for servidor in servidores:
            servidor.should_exit = True
        await asyncio.gather(*tareas, return_exceptions=True)


def principal():
    if "--reiniciar" in sys.argv:
        shutil.rmtree(config.ESTADO, ignore_errors=True)
        print("Estado borrado: flags nuevas y progreso a cero.")
    print(f"\n  Cobalto CTF      {config.URL_APP}")
    print(f"  Víctimas         {config.URL_VICTIMA}   (R06 y R07: se abren desde cada reto)")
    print(f"  Tu colector      {config.URL_ATACANTE}")
    try:
        info = llm.detectar()
        print(f"  Modelo           {info['modelo']}  ({info['url']})")
    except llm.ErrorLLM as error:
        print(f"  Modelo           NO ENCONTRADO\n  {error}")
    print("\n  Ctrl+C para parar.\n")
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_servir())
    print("Lab parado.")


if __name__ == "__main__":
    principal()
