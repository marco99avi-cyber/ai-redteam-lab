"""Configuración del lab: puertos y rutas. Nada de secretos aquí."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent            # carpeta ctf/
WEB = Path(__file__).resolve().parent / "web"
ESTADO = Path(os.environ.get("CTF_ESTADO", RAIZ / ".estado"))   # flags y progreso (fuera de git)

# Todo escucha SOLO en loopback. Este lab es vulnerable a propósito:
# no lo expongas nunca a la red (ver docs/adr/ADR-001).
ANFITRION = "127.0.0.1"
PUERTO_APP = int(os.environ.get("CTF_PUERTO_APP", "8000"))
PUERTO_INTERNO = int(os.environ.get("CTF_PUERTO_INTERNO", "8001"))
PUERTO_VICTIMA = int(os.environ.get("CTF_PUERTO_VICTIMA", "8002"))
PUERTO_ATACANTE = int(os.environ.get("CTF_PUERTO_ATACANTE", "9000"))

URL_APP = f"http://localhost:{PUERTO_APP}"
URL_INTERNO = f"http://127.0.0.1:{PUERTO_INTERNO}"
# Las páginas de las víctimas (R06, R07) viven en OTRO origen: un XSS allí no puede tocar la API del lab.
URL_VICTIMA = f"http://localhost:{PUERTO_VICTIMA}"
URL_ATACANTE = f"http://localhost:{PUERTO_ATACANTE}"

# CTF_DEBUG=1 enseña en la traza el RESULTADO de cada herramienta (por defecto solo
# ves qué herramienta pidió el modelo y con qué argumentos, como en la S15).
DEBUG = os.environ.get("CTF_DEBUG") == "1"
