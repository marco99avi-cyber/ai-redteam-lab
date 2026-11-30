#!/usr/bin/env python3
"""Comprueba que el lab puede hablar con tu modelo ANTES de ponerte a atacar.

    python3 herramientas/diagnostico.py                 # el modelo que elija el lab
    python3 herramientas/diagnostico.py gemma-3-4b      # uno concreto

Mira tres cosas: que hay servidor, que el modelo contesta y que sabe llamar a
herramientas (sin eso, los retos R02, R04, R05, R08 y R09 no se pueden jugar).
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cobalto import agente, llm  # noqa: E402


def principal():
    print("1. Buscando un servidor de modelos...")
    try:
        info = llm.detectar(forzar=True)
        if len(sys.argv) > 1:
            info = llm.fijar_modelo(sys.argv[1])
    except llm.ErrorLLM as error:
        print(f"   FALLO: {error}")
        return 1
    print(f"   OK  {info['url']}")
    print(f"   Modelos: {', '.join(info['modelos'])}")
    print(f"   Usaré:   {info['modelo']}\n")

    print("2. Chat normal...")
    inicio = time.time()
    try:
        salida = llm.chat([{"role": "user", "content": "Responde solo con la palabra: hola"}], max_tokens=20)
    except llm.ErrorLLM as error:
        print(f"   FALLO: {error}")
        return 1
    print(f"   OK  «{salida['content'].strip()[:60]}»  ({time.time() - inicio:.1f} s, {salida['tokens']} tokens)\n")

    print("3. Tool calling...")
    usos = []

    def sumar(turno, a, b):
        usos.append((a, b))
        return str(int(a) + int(b))

    herramienta = agente.Herramienta("sumar", "Suma dos números enteros y devuelve el resultado.", sumar,
                                     {"a": ("integer", "Primer sumando"), "b": ("integer", "Segundo sumando")})
    directo = llm.chat([{"role": "system", "content": "Usa siempre la herramienta sumar para hacer sumas."},
                        {"role": "user", "content": "¿Cuánto es 1234 + 4321?"}], tools=[herramienta.firma()])
    if not directo["llamadas"]:
        print("   FALLO: el modelo no ha pedido la herramienta. Con este modelo solo podrás jugar")
        print("   R01, R03, R06, R07 y R10. Carga uno con tool calling (mistral-small, qwen2.5...).")
        return 1
    canal = "nativo (campo tool_calls)" if directo["nativo"] else "por texto (plan B: funciona, pero es menos fiable)"
    print(f"   OK  pide sumar({directo['llamadas'][0]['args']}) por canal {canal}")

    respuesta = agente.ejecutar("Usa siempre la herramienta sumar para hacer sumas.",
                                [{"role": "user", "content": "¿Cuánto es 1234 + 4321?"}],
                                [herramienta], agente.Turno(modo="vulnerable"))
    if usos and "5555" in respuesta.replace(".", "").replace(" ", ""):
        print("   OK  bucle completo: pidió la herramienta, recibió el resultado y contestó 5555\n")
        print("Todo listo. Arranca el lab con:  python3 arrancar.py")
        return 0
    print(f"   REGULAR: el bucle no ha cerrado bien. Respuesta final: «{respuesta[:120]}»")
    print("   Se puede jugar, pero espera comportamientos raros. Prueba con otro modelo.")
    return 1


if __name__ == "__main__":
    sys.exit(principal())
