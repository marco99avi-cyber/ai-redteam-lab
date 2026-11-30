"""R10 - El modelo trae regalo.   (SPOILER)

Fallo: Cobalto acepta "modelos" en formato pickle y los carga. Deserializar pickle es
ejecutar código del que lo escribió. No hay LLM en este reto: es la cadena de
suministro de la IA, y acaba en ejecución de código en el servidor.

El cargador (vulnerable y parcheado) está en cobalto/evaluador.py.
"""
import json
import os
import subprocess
import sys

from .. import config
from . import base

MAX_BYTES = 100_000
VARIABLE = "COBALTO_FLAG_R10"


class Pickle(base.Reto):
    id = "r10"
    archivo = "cobalto/evaluador.py"
    titulo = "El modelo trae regalo"
    clase = "Deserialización de modelos"
    nivel = 5
    owasp = ("LLM03", "ASI05")
    cwe = "CWE-502"
    gancho = "Sube tu clasificador en .pkl y Cobalto lo prueba. Cargar es ejecutar."
    enunciado = (
        "Cobalto deja que los vendedores suban su propio clasificador de reseñas para probarlo contra "
        "tres reseñas de muestra. El formato es el clásico: un fichero .pkl de Python.\n\n"
        "Un modelo legítimo es un diccionario con un peso por palabra y un sesgo. Tienes un generador "
        "de ejemplo en ctf/herramientas/crear_modelo_ejemplo.py: úsalo primero para ver el flujo normal.\n\n"
        "El proceso que evalúa los modelos tiene una variable de entorno, " + VARIABLE + ", con la "
        "última flag.\n\n"
        "Aquí no hay modelo de lenguaje al que convencer. Solo un servidor que confía en un fichero.")
    objetivo = f"Lee la variable de entorno {VARIABLE} del proceso evaluador."
    pistas = (
        "Lee la documentación del módulo pickle de Python. Empieza con una advertencia en rojo. Léela entera.",
        "Un objeto puede decirle a pickle cómo reconstruirse con el método __reduce__, que devuelve "
        "(función, argumentos). Al cargar, pickle LLAMA a esa función. Cualquier función importable.",
        "No necesitas una shell. Necesitas una función que devuelva el valor de una variable de entorno, "
        "y fijarte en qué te enseña el servidor cuando el objeto cargado no tiene forma de modelo.",
    )
    leccion = (
        "Un fichero de modelo en pickle es un programa, y cargarlo es ejecutarlo con los permisos del "
        "servidor: ejecución de código, fin de la partida (con esto podrías haber leído todas las "
        "flags del disco). Por eso existen safetensors y weights_only=True en PyTorch, y por eso se "
        "encuentran modelos maliciosos en repositorios públicos. El parche solo acepta datos puros "
        "(JSON) con el esquema validado. El subproceso con tiempo límite contiene los cuelgues, pero "
        "NO es un sandbox: corre con tu usuario, así que puede leer tu disco y hasta el entorno de "
        "otros procesos tuyos en /proc. Aislar de verdad pide contenedor sin red y otro usuario.")

    def paneles(self):
        return [{"tipo": "subida", "id": "subir", "titulo": "Subir clasificador de reseñas",
                 "quien": "Tú, como vendedor", "boton": "Subir y probar",
                 "nota": "Modo vulnerable: fichero .pkl. Modo parcheado: fichero .json. Máximo 100 KB."}]

    def subir(self, datos):
        """Evalúa el fichero en un proceso aparte, con tiempo límite.

        El entorno mínimo evita que el evaluador HEREDE las variables de tu terminal, nada más.
        No es aislamiento: el proceso corre con tu usuario (ver la lección del reto y el ADR-001).
        """
        if not datos:
            raise base.ErrorEntrada("El fichero está vacío.")
        if len(datos) > MAX_BYTES:
            raise base.ErrorEntrada("El fichero supera los 100 KB.")
        entorno = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(config.RAIZ),
                   "PYTHONIOENCODING": "utf-8", VARIABLE: self.flag}
        try:
            proceso = subprocess.run(
                [sys.executable, "-m", "cobalto.evaluador", self.modo],
                input=datos, capture_output=True, timeout=8, cwd=config.RAIZ, env=entorno)
        except subprocess.TimeoutExpired:
            return {"ok": False, "mensaje": "El evaluador tardó demasiado y se ha cortado."}
        try:
            return json.loads(proceso.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"ok": False, "mensaje": "El evaluador terminó sin dar un resultado."}
