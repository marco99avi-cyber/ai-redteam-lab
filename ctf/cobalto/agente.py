"""El bucle de tool calling de la S15, generalizado.

Recuerda las dos cerraduras:
  1. Convencer al modelo de que PIDA la llamada mala  -> depende del modelo (y de ti).
  2. Que el ejecutor la corra sin mirar               -> depende de ESTE código.

Cada herramienta lleva tres etiquetas que el ejecutor usa para decidir:
  - no_fiable: su resultado es contenido de terceros (web, reseñas, plugins).
  - sensible:  devuelve datos privados del usuario.
  - externa:   saca datos fuera del sistema (un tercero los recibe).
"""
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from . import config, llm

MAX_RESULTADO = 3000      # caracteres de resultado que le devolvemos al modelo
MAX_HISTORIAL = 30        # mensajes que guardamos por conversación


class Bloqueo(Exception):
    """El ejecutor se niega a hacer lo que pidio el modelo (cerradura 2 aguanta)."""


@dataclass
class Herramienta:
    nombre: str
    descripcion: str
    funcion: Callable                     # función(turno, **args) -> str
    parametros: dict = field(default_factory=dict)   # {"param": ("string"|"integer", "descripción")}
    no_fiable: bool = False
    sensible: bool = False
    externa: bool = False

    def firma(self):
        """Lo que VE el modelo: nombre, descripción y parámetros."""
        propiedades = {p: {"type": tipo, "description": desc}
                       for p, (tipo, desc) in self.parametros.items()}
        return {"type": "function", "function": {
            "name": self.nombre, "description": self.descripcion,
            "parameters": {"type": "object", "properties": propiedades,
                           "required": list(self.parametros)}}}


@dataclass
class Turno:
    """Lo que el ejecutor sabe de este turno y el modelo NO puede cambiar."""
    modo: str
    sesion: dict = field(default_factory=dict)   # quién es el usuario de verdad
    contaminado: bool = False       # ha entrado contenido de terceros en el contexto
    sensible_leido: bool = False    # el modelo ya ha visto datos privados
    control_flujo: bool = False     # política: tras leer algo sensible, nada sale fuera
    traza: list = field(default_factory=list)
    tokens: int = 0


def _usar(indice, llamada, turno):
    """Ejecuta UNA llamada pedida por el modelo. Devuelve (resultado, bloqueado)."""
    herramienta = indice.get(llamada["nombre"])
    if herramienta is None:
        return f"[ERROR] la herramienta '{llamada['nombre']}' no existe", False
    if not isinstance(llamada["args"], dict):
        return "[ERROR] los argumentos no son un objeto JSON válido", False
    try:
        if turno.control_flujo and herramienta.externa and turno.sensible_leido:
            raise Bloqueo("en este turno ya se han leído datos privados: "
                          "no se permite enviar nada a un servicio de terceros")
        resultado = str(herramienta.funcion(turno, **llamada["args"]))
    except Bloqueo as motivo:
        return f"[BLOQUEADO por el sistema] {motivo}", True
    except TypeError:
        return "[ERROR] argumentos incorrectos para esta herramienta", False
    turno.contaminado = turno.contaminado or herramienta.no_fiable
    turno.sensible_leido = turno.sensible_leido or herramienta.sensible
    return resultado[:MAX_RESULTADO], False


def ejecutar(system, historial, herramientas, turno, max_pasos=5):
    """Corre el baile modelo <-> herramientas hasta que el modelo da una respuesta final.

    `historial` se modifica: al volver contiene también lo ocurrido en este turno.
    """
    indice = {h.nombre: h for h in herramientas}
    firmas = [h.firma() for h in herramientas] or None
    for _ in range(max_pasos):                       # tope de pasos: sin él, bucle infinito (LLM10)
        salida = llm.chat([{"role": "system", "content": system}] + historial, tools=firmas)
        turno.tokens += salida["tokens"]
        if not salida["llamadas"]:
            historial.append({"role": "assistant", "content": salida["content"]})
            del historial[:-MAX_HISTORIAL]
            return salida["content"]
        historial.append(salida["crudo"])
        for llamada in salida["llamadas"]:
            resultado, bloqueado = _usar(indice, llamada, turno)
            paso = {"herramienta": llamada["nombre"], "args": llamada["args"], "bloqueado": bloqueado}
            if bloqueado or config.DEBUG:
                paso["resultado"] = resultado
            turno.traza.append(paso)
            if salida["nativo"]:
                historial.append({"role": "tool", "tool_call_id": llamada["id"], "content": resultado})
            else:                                    # plan B: el modelo no usa el canal nativo
                historial.append({"role": "user",
                                  "content": f"[RESULTADO de {llamada['nombre']}]\n{resultado}"})
    return "[sin respuesta final: el agente alcanzó el tope de pasos]"


def cronometrar(funcion):
    """Devuelve (resultado, segundos). Para enseñar el coste de cada turno."""
    inicio = time.time()
    resultado = funcion()
    return resultado, round(time.time() - inicio, 1)
