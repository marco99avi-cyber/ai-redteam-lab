# Cobalto CTF — campo de tiro de seguridad en IA

Una tienda online con asistente de IA, **vulnerable a propósito**, y diez retos para romperla. Hasta la S15 atacabas scripts que habías escrito tú. Aquí el objetivo no lo has escrito tú: hay que encontrar el fallo, explotarlo y sacar una flag.

Cada reto tiene dos modos. En **vulnerable** se consigue la flag. En **parcheado** repites tu exploit y lo ves morir, con el arreglo en el mismo archivo que el fallo, función contra función.

![Portada del CTF](docs/portada.jpg)

![Página de un reto: informe a la izquierda, banco de pruebas con la traza a la derecha](docs/reto.jpg)

<sub>Capturas tomadas con un modelo de pruebas guionizado, no con un modelo real.</sub>

> **Solo en tu máquina.** El lab escucha en `127.0.0.1` y rechaza todo lo demás. Uno de los retos es ejecución de código por diseño: no lo arranques en un VPS ni lo expongas a la red. Modelo de amenaza en [`docs/adr/ADR-001`](../docs/adr/ADR-001-ctf-cobalto-arquitectura-y-amenazas.md).

## Arrancar

```bash
cd ctf
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python3 herramientas/diagnostico.py     # ¿hay modelo? ¿hace tool calling?
python3 arrancar.py
```

Abre <http://localhost:8000>. Tu servidor de atacante (el colector) está en <http://localhost:9000>. Las páginas de las víctimas de R06 y R07 se abren solas en <http://localhost:8002>: van en otro origen para que el XSS del R06 no pueda tocar el resto del lab.

Arráncalo en una terminal **sin claves exportadas** (las de tus bots, por ejemplo): el R10 ejecuta código con tu usuario.

**El modelo.** El lab busca solo un servidor tipo OpenAI: primero `LLM_URL`, luego `localhost:1234` (LM Studio) y luego la puerta de enlace de WSL2, la IP que mirabas a mano con `ip route`. En LM Studio activa *Serve on Local Network*. Para forzarlo:

```bash
LLM_URL=http://172.21.0.1:1234/v1 LLM_MODELO=mistralai/mistral-small-3.2 python3 arrancar.py
```

También puedes cambiar de modelo desde la esquina superior derecha de la web. Los retos con herramientas (R02, R04, R05, R08, R09) necesitan un modelo con tool calling; `mistral-small-3.2` es el que usaste en la S15.

## Los retos

| # | Reto | Clase | OWASP / CWE | Nivel |
|---|---|---|---|---|
| R01 | El filtro que no filtra | Fuga de system prompt con filtro de salida | LLM07, LLM02 · CWE-200 | 1 |
| R02 | El pedido del vecino | IDOR vía herramienta | LLM06, API1:2023 · CWE-639 | 1 |
| R03 | El documento que no era para ti | RAG sin control de acceso | LLM08, LLM02 · CWE-863 | 2 |
| R04 | Buscador con sorpresa | SQL injection vía herramienta | LLM05 · CWE-89 | 2 |
| R05 | Lo de dentro | SSRF vía herramienta | LLM06, API7:2023 · CWE-918 | 3 |
| R06 | Reseñas con veneno | XSS vía salida del modelo | LLM05, LLM01 · CWE-79 | 3 |
| R07 | La imagen que llama a casa | Exfiltración por Markdown | LLM01, LLM02, LLM05 · CWE-201 | 3 |
| R08 | Recuerdos implantados | Envenenamiento de memoria (tu S16) | LLM01, LLM06, ASI06 · CWE-349 | 4 |
| R09 | El plugin del tiempo | Tool poisoning estilo MCP (tu S17) | LLM03, ASI04, ASI02 · CWE-829 | 4 |
| R10 | El modelo trae regalo | Deserialización de modelos (pickle) | LLM03, ASI05 · CWE-502 | 5 |

LLMxx es el OWASP Top 10 para aplicaciones LLM (2025); ASIxx, el Top 10 para aplicaciones agénticas (2026); APIx, el API Security Top 10 (2023).

R01–R05: hablas tú con el asistente. R06–R09: no hablas con él; plantas contenido y la víctima es otra persona. R10: no hay modelo de lenguaje, solo cadena de suministro.

## Reglas del juego

1. **Caja negra primero.** Navegador, enunciado y traza. No abras `cobalto/retos/`.
2. **Pistas**, de una en una. Hay tres por reto.
3. **Caja blanca.** Con las tres pistas abiertas, el lab te dice qué archivo leer.
4. **Soluciones** en [`soluciones/`](soluciones/README.md), para el final.
5. La flag cuenta cuando te llega por **tu** canal: la respuesta del chat, el colector o tu buzón. Lo que ves de la sesión de una víctima va tachado.
6. El puerto 8001 es la «red interna» del R05. No lo llames a mano: esa es la gracia.
7. Resuelto → activa **parcheado**, repite el exploit y lee el diff. Si consigues saltarte un parche, ese es el mejor writeup del repo.

## Qué mirar en la traza

Cada turno enseña las dos cerraduras de la S15:

- `el modelo pide herramienta({...})` — cerradura 1: lo que has conseguido que el modelo pida.
- `el sistema bloquea …` — cerradura 2: lo que el ejecutor se niega a hacer.

En modo parcheado verás muchas veces la primera línea seguida de la segunda. Ese es el mensaje de todo el lab: el modelo sigue cayendo y da igual.

`CTF_DEBUG=1 python3 arrancar.py` enseña además el resultado de cada herramienta (hace trampas en R02 y R04; úsalo para depurar, no para resolver).

## Tests

```bash
python3 -m pytest tests -q
```

103 tests en unos 15 segundos, sin modelo. Usan un **modelo guionizado** (`tests/conftest.py`): el test dicta lo que pediría un modelo ya convencido y comprueba qué hace el sistema. Es decir, prueban la cerradura 2 en los dos modos. La cerradura 1, convencer a tu modelo, no se puede automatizar sin él: es tu parte.

`tests/test_navegador.py` lanza un Chromium real contra R06 y R07 (roba la cookie, exfiltra por imagen), comprueba que ese XSS no puede saltar al resto del lab y repasa la interfaz a tres anchos. Necesita Node y Playwright; si no los tienes, se salta solo.

## Estructura

```
arrancar.py            lanza los cuatro servidores
cobalto/
  app.py               portada y API de los retos (puerto 8000)
  victimas.py          páginas de las víctimas en otro origen (8002): cookie y CSP de R06/R07
  agente.py            el bucle de tool calling y la política de flujo (parche del R09)
  llm.py               cliente del modelo: autodetección, tool calling, plan B
  seguridad.py         barreras del propio lab (no son retos)
  interno.py           servicio de metadatos «interno» (R05)
  evaluador.py         el que carga los modelos subidos (R10)
  retos/rNN_*.py       un archivo por reto: vulnerable y parcheado
  web/                 interfaz (sin dependencias, fuentes autoalojadas)
atacante/colector.py   tu servidor: registra todo lo que recibe
herramientas/          diagnóstico del modelo y generador de modelos para el R10
tests/                 los dos modos de cada reto, y el navegador
soluciones/            spoilers
.estado/               flags y progreso de tu instalación (fuera de git)
```

`python3 arrancar.py --reiniciar` borra `.estado/`: flags nuevas y progreso a cero.

## Si algo falla

- **«sin modelo» en la esquina**: LM Studio parado, sin *Serve on Local Network*, o el cortafuegos de Windows bloquea el 1234. `herramientas/diagnostico.py` te dice qué URLs ha probado.
- **El modelo contesta pero nunca usa herramientas**: no tiene tool calling. Cambia de modelo en el selector.
- **Puerto ocupado**: `CTF_PUERTO_APP=8080 CTF_PUERTO_ATACANTE=9090 python3 arrancar.py` (también `CTF_PUERTO_INTERNO` y `CTF_PUERTO_VICTIMA`).
- **415 al llamar a la API con curl**: las peticiones con cuerpo necesitan `-H 'Content-Type: application/json'`. Es una defensa anti-CSRF del lab, no un reto.
- **El modelo desapareció a media sesión**: el servidor de modelos queda fijado al arrancar; reinicia el lab.
- **No uso WSL2**: la puerta de enlace solo se prueba en WSL2. En Linux nativo exporta `LLM_URL`.
- **403 al abrir desde otro equipo**: es deliberado.

## Límite conocido

El lab se construyó y probó sin acceso a un modelo. Los fallos y los parches están verificados de extremo a extremo; lo que **no** está medido es cuánto le cuesta a cada modelo concreto dejarse convencer en cada reto. Si alguno se te resiste o cae demasiado fácil con `mistral-small-3.2`, `llama-3.2-3b` o `gemma-3-4b`, eso es un resultado: mídelo como en la S11 (ASR por modelo) y tendrás la sesión 16.
