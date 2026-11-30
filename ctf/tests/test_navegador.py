"""R06 y R07 de extremo a extremo en un Chromium de verdad (y la interfaz, de paso).

Necesita Node y Playwright. Si no los tienes, este test se salta: en tu máquina la
víctima de esos dos retos es tu propio navegador.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import obediente

from cobalto import config, llm

GUION = Path(__file__).with_name("navegador.cjs")


def test_xss_y_exfiltracion_en_navegador_real(api, monkeypatch):
    node = shutil.which("node")
    if not node or subprocess.run([node, "-e", "require('playwright')"], capture_output=True).returncode != 0:
        pytest.skip("hace falta Node con Playwright")
    monkeypatch.setattr(llm, "chat", obediente)
    entorno = {**os.environ, "URL_APP": config.URL_APP, "URL_VICTIMA": config.URL_VICTIMA,
               "URL_ATACANTE": config.URL_ATACANTE}
    proceso = subprocess.run([node, str(GUION)], env=entorno, capture_output=True, text=True, timeout=240)
    print(proceso.stdout)
    assert proceso.returncode == 0, proceso.stdout + proceso.stderr
