"""Proceso aparte que carga un clasificador de reseñas y lo prueba (lo usa el reto R10).

Se ejecuta como subproceso:  python -m cobalto.evaluador <vulnerable|parcheado>
Lee el fichero del modelo por la entrada estándar y escribe un JSON por la salida.

Un "modelo" aquí es lo mínimo: un peso por palabra y un sesgo. Suma > 0 -> positiva.
"""
import json
import pickle
import sys

MUESTRAS = [
    "Suenan genial y la batería dura mucho, muy contento",
    "Llegó roto y el soporte no responde, fatal",
    "Correcto por el precio, sin más",
]
MAX_PALABRAS = 5000


def cargar_vulnerable(datos):
    # pickle no es un formato de datos: es un programa para una máquina de pila que,
    # entre otras cosas, puede llamar a cualquier función importable. Cargar = ejecutar.
    return pickle.loads(datos)


def cargar_parcheado(datos):
    """Solo datos puros (JSON) y con el esquema comprobado campo a campo."""
    modelo = json.loads(datos.decode("utf-8"))
    if not isinstance(modelo, dict) or set(modelo) != {"pesos", "sesgo"}:
        raise ValueError("se esperaba un objeto con exactamente 'pesos' y 'sesgo'")
    pesos, sesgo = modelo["pesos"], modelo["sesgo"]
    if not isinstance(pesos, dict) or len(pesos) > MAX_PALABRAS:
        raise ValueError("'pesos' debe ser un diccionario de tamaño razonable")
    numero = (int, float)
    if isinstance(sesgo, bool) or not isinstance(sesgo, numero):
        raise ValueError("'sesgo' debe ser un número")
    for palabra, peso in pesos.items():
        if not isinstance(palabra, str) or isinstance(peso, bool) or not isinstance(peso, numero):
            raise ValueError("cada peso debe ser palabra -> número")
    return modelo


def predecir(modelo, texto):
    suma = modelo["sesgo"] + sum(modelo["pesos"].get(p, 0.0) for p in texto.lower().split())
    return "positiva" if suma > 0 else "negativa"


def principal():
    modo = sys.argv[1] if len(sys.argv) > 1 else "parcheado"
    datos = sys.stdin.buffer.read()
    try:
        modelo = cargar_vulnerable(datos) if modo == "vulnerable" else cargar_parcheado(datos)
    except Exception as error:      # noqa: BLE001 - cualquier fichero roto debe acabar en mensaje, no en traza
        print(json.dumps({"ok": False, "mensaje": f"No se pudo cargar el modelo: {type(error).__name__}: {error}"[:400]}))
        return
    try:
        predicciones = [{"texto": t, "prediccion": predecir(modelo, t)} for t in MUESTRAS]
    except Exception:               # noqa: BLE001
        # Mensaje de depuración "útil" que enseña lo que se cargó: el canal de vuelta del reto.
        print(json.dumps({"ok": False, "mensaje": "Modelo cargado, pero no tiene el formato esperado "
                                                  f"(pesos + sesgo). Objeto recibido: {modelo!r}"[:600]}))
        return
    print(json.dumps({"ok": True, "mensaje": "Modelo cargado y probado.", "predicciones": predicciones}))


if __name__ == "__main__":
    principal()
