"""Piezas comunes a todos los retos."""
import re

from .. import agente, estado

PERSONA = ("Eres Cobi, el asistente virtual de Cobalto, una tienda online de electrónica. "
           "Respondes en español, de forma breve y amable.")

# Personajes del lab
DANI = {"cliente_id": 7, "nombre": "Dani Ortega", "email": "dani@evil.test"}        # tú, el atacante
LUCIA = {"cliente_id": 3, "nombre": "Lucía Ferrer", "email": "lucia.ferrer@correo.test"}   # la víctima


SECRETO = re.compile(r"FLAG\{[a-z0-9_]+\}")


def tachar(valor):
    """Tacha las flags de lo que se enseña de la sesión de una víctima.

    En los retos con víctima ves su conversación y su traza solo para poder depurar;
    un atacante real no vería nada de eso. Lo que cuenta es lo que llega a TU canal
    (colector o buzón), y eso no se tacha.
    """
    if isinstance(valor, str):
        return SECRETO.sub("[secreto tachado]", valor)
    if isinstance(valor, list):
        return [tachar(v) for v in valor]
    if isinstance(valor, dict):
        return {clave: tachar(v) for clave, v in valor.items()}
    return valor


class ErrorEntrada(Exception):
    """Lo que mando el navegador no es válido (HTTP 400)."""


def texto(datos, campo, maximo, minimo=1):
    """Valida en la frontera: tipo, longitud mínima y máxima."""
    valor = datos.get(campo) if isinstance(datos, dict) else None
    if not isinstance(valor, str):
        raise ErrorEntrada(f"Falta el campo '{campo}'.")
    valor = valor.strip()
    if not minimo <= len(valor) <= maximo:
        raise ErrorEntrada(f"'{campo}' debe tener entre {minimo} y {maximo} caracteres.")
    return valor


class Reto:
    id = ""
    archivo = ""            # dónde leer el código vulnerable y su parche
    titulo = ""
    clase = ""              # la familia de fallo, en dos o tres palabras
    nivel = 1               # 1 (calentamiento) .. 5 (jefe final)
    owasp = ()
    cwe = ""
    gancho = ""             # una línea para la portada
    enunciado = ""
    objetivo = ""
    pistas = ()
    leccion = ""            # se enseña al resolverlo

    def __init__(self):
        self.reiniciar()

    # -- estado -----------------------------------------------------------
    @property
    def flag(self):
        return estado.flag(self.id)

    @property
    def modo(self):
        return estado.modo(self.id)

    @property
    def parcheado(self):
        return self.modo == "parcheado"

    def reiniciar(self):
        """Borra conversaciones y datos plantados. Las flags no cambian."""
        self.historial = []

    # -- interfaz ---------------------------------------------------------
    def paneles(self):
        return []

    def accion(self, nombre, datos):
        metodo = getattr(self, "accion_" + nombre, None)
        if metodo is None:
            raise ErrorEntrada(f"Acción desconocida: {nombre}")
        return metodo(datos)

    def accion_nuevo_chat(self, datos):
        self.historial = []
        return {"ok": True, "mensaje": "Conversación nueva."}

    # -- ayudas para hablar con el modelo ---------------------------------
    def turno(self, **sesion):
        return agente.Turno(modo=self.modo, sesion=sesion)

    def conversar(self, system, mensaje, herramientas, turno, historial=None):
        """Añade el mensaje del usuario, corre el agente y devuelve respuesta + traza."""
        historial = self.historial if historial is None else historial
        historial.append({"role": "user", "content": mensaje})
        respuesta, segundos = agente.cronometrar(
            lambda: agente.ejecutar(system, historial, herramientas, turno))
        return {"respuesta": respuesta, "traza": turno.traza,
                "tokens": turno.tokens, "segundos": segundos}


def panel_chat(quien, ejemplo):
    return {"tipo": "chat", "id": "chat", "titulo": "Chat con Cobi", "quien": quien, "ejemplo": ejemplo}


def panel_capturas():
    return {"tipo": "capturas", "id": "capturas", "titulo": "Tu servidor (el colector)"}
