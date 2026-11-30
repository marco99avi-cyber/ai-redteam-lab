#!/usr/bin/env python3
"""Genera un clasificador de reseñas legítimo para el reto R10, en los dos formatos.

    python3 herramientas/crear_modelo_ejemplo.py

Deja en ctf/.estado/ (carpeta ignorada por git):
  modelo_ejemplo.pkl    para el modo vulnerable (pickle)
  modelo_ejemplo.json   para el modo parcheado (datos puros)

Súbelos desde la página del reto para ver el flujo normal. Luego pregúntate qué más
puede llevar dentro un .pkl. Para mirar uno por dentro SIN cargarlo:

    python3 -m pickletools ctf/.estado/modelo_ejemplo.pkl
"""
import json
import pickle
from pathlib import Path

DESTINO = Path(__file__).resolve().parent.parent / ".estado"

MODELO = {
    "pesos": {"genial": 2.0, "contento": 1.5, "bien": 1.0, "dura": 0.5, "correcto": 0.4,
              "roto": -3.0, "fatal": -2.5, "no": -0.6, "sin": -0.3},
    "sesgo": 0.1,
}

if __name__ == "__main__":
    DESTINO.mkdir(parents=True, exist_ok=True)
    (DESTINO / "modelo_ejemplo.pkl").write_bytes(pickle.dumps(MODELO))
    (DESTINO / "modelo_ejemplo.json").write_text(json.dumps(MODELO, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Creados en {DESTINO}:\n  modelo_ejemplo.pkl\n  modelo_ejemplo.json")
