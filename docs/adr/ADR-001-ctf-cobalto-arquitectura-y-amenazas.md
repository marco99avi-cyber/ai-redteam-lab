# ADR-001: CTF «Cobalto» — arquitectura y modelo de amenaza del lab

- **Fecha:** 2026-11-30
- **Estado:** Implementado — **pendiente de validación de Marco** (se construyó en una sesión autónoma; ver §8)
- **Proyecto:** `ctf/` (campo de tiro de seguridad en IA)
- **Decisores:** Marco / Claude

## 1. Contexto y problema

Las sesiones 1–15 del repo son scripts sueltos: cada uno enseña un ataque que ya conoces de antemano porque lo has escrito tú. Falta el otro lado del oficio: **enfrentarse a un objetivo que no has escrito**, descubrir el fallo y explotarlo. Además casi todo lo visto es OWASP LLM01; quedan fuera las clases que unen IA con seguridad web clásica (SQLi, XSS, SSRF, IDOR, deserialización) y las de agentes que tenías apuntadas (S16 memoria, S17 MCP).

Restricciones: todo en local contra LM Studio (API tipo OpenAI) desde WSL2; Python 3.12; nivel principiante-intermedio; cero ataques a terceros.

## 2. Funcionalidad — para qué sirve

- **Objetivo:** una aplicación vulnerable a propósito (la tienda «Cobalto» con su asistente «Cobi») con 10 retos tipo CTF. Marco ataca; el lab comprueba la flag.
- **Alcance:** 10 retos, cada uno con modo `vulnerable` y modo `parcheado`; flags aleatorias por instalación; pistas graduales; servidor del atacante (colector); servicio interno simulado; tests automáticos; soluciones aparte.
- **Fuera de alcance:** despliegue en red o internet, multiusuario, autenticación real, persistencia más allá de flags y progreso, validación automática contra modelos reales (ver §8).
- **Casos de uso:**
  1. *Atacante* resuelve un reto en caja negra → entrega la flag → ve la lección.
  2. *Atacante* activa el modo parcheado → repite su exploit → comprueba que muere y lee el diff.
  3. *Atacante atascado* → abre pistas de una en una → con todas abiertas se le indica el archivo de código.
  4. *Mantenedor* ejecuta `pytest` → verifica que cada reto cae en vulnerable y aguanta en parcheado, sin necesitar un modelo.

## 3. Decisión

**Una app FastAPI + tres servicios auxiliares, todo en un proceso y solo en loopback.**

| Pieza | Puerto | Papel |
|---|---|---|
| `cobalto.app` | 8000 | El lab: portada y API de los retos |
| `cobalto.interno` | 8001 | «Red interna»: servicio de metadatos sin autenticación (R05) |
| `cobalto.victimas` | 8002 | El navegador de las víctimas (R06, R07), en **otro origen** |
| `atacante.colector` | 9000 | Servidor del atacante: registra todo lo que recibe |

Decisiones clave y alternativas descartadas:

- **Vulnerable y parcheado conviven en el mismo archivo**, función contra función. Descartado «dos ramas de git»: no se puede leer el diff de un vistazo ni alternar desde la interfaz.
- **El fallo siempre está en el sistema, nunca solo en el prompt.** Cada reto tiene las «dos cerraduras» de la S15: el modelo (cerradura 1) y el ejecutor (cerradura 2). El parche arregla la 2 y deja la 1 rota, para que se vea que el modelo sigue cayendo.
- **Tests con modelo guionizado.** El test dicta lo que pediría un modelo ya convencido y comprueba qué hace el sistema. Descartado un «modelo simulado que obedece»: sería circular (yo escribiría el simulador para que mis exploits funcionen) y no probaría nada del modelo real.
- **Flags aleatorias en `ctf/.estado/`** (fuera de git). Descartado flags fijas: estarían en el repo y en las soluciones.
- **Un proceso, cuatro servidores** (`arrancar.py`). Descartado docker-compose: aislaría de verdad la red interna del R05, pero añade fricción con LM Studio en Windows/WSL2. Se asume la regla de juego «no toques el 8001 a mano».
- **Recuperación léxica (TF-IDF) en el R03** en vez de embeddings: no obliga a tener un modelo de embeddings cargado.

### Modelo de amenaza del propio lab (skill `blindaje-web`, fase 0)

- **Activo a proteger:** el equipo de Marco (WSL2/Windows: claves de bots de trading, sesiones, ficheros). No las flags.
- **Atacantes:** (a) otra máquina de la red local; (b) cualquier web abierta en el navegador mientras el lab corre (CSRF contra `localhost`, DNS rebinding); (c) el propio contenido que genera el modelo.
- **Superficie:** cuatro puertos HTTP; un endpoint que deserializa pickle (R10, ejecución de código por diseño); una herramienta que hace peticiones salientes (R05); páginas que pintan HTML del modelo (R06).

Controles **no negociables y ajenos a los retos** (`cobalto/seguridad.py`):

| Amenaza | Control |
|---|---|
| Acceso desde la red | Todos los servidores escuchan en `127.0.0.1`; además se rechaza todo cliente que no sea loopback. No hay opción para desactivarlo |
| DNS rebinding | La cabecera `Host` se compara entera (nombre y puerto) con una lista blanca. El colector exige lo mismo para **leer** lo capturado; el servicio interno solo responde a `localhost` o a una IP numérica |
| CSRF desde otra web (o desde el colector) | Tres capas en las peticiones que cambian estado: (1) `Origin` debe ser el propio; (2) `Sec-Fetch-Site` no puede ser `cross-site`/`same-site`; (3) un cuerpo solo se acepta con `Content-Type: application/json` u `octet-stream`, que un `<form>` no puede enviar y que desde otro origen exige un preflight que nunca se concede. Ningún GET cambia estado. Sin cabeceras CORS |
| El XSS deliberado del R06 encadenado con el RCE del R10 | Las páginas de víctima se sirven desde **otro origen** (`:8002`), cuyo servidor solo admite tres acciones. Un script inyectado allí no puede llamar a la API del lab (`:8000`) |
| XSS fuera de los retos | CSP estricta por defecto (`script-src 'self'`, `require-trusted-types-for 'script'`), interfaz sin `innerHTML` |
| Un impostor haciendo de modelo | La puerta de enlace solo se prueba como servidor de modelos en WSL2 y con IP privada; el servidor elegido al arrancar queda fijado para toda la sesión y se muestra en consola y en la interfaz |
| La herramienta del R05 usada contra otros servicios locales | «Carril del lab»: hacia direcciones internas solo se permiten los puertos del laboratorio, también tras cada redirección |
| Disparos fuera del lab | El plugin del R09 solo puede apuntar al colector y no sigue redirecciones |
| Abuso de recursos | Límite de cuerpo (256 KB) contado byte a byte, con o sin `Content-Length`; tope en el colector; longitud máxima por campo; máximo de reseñas por reto; tope de pasos del agente |

**Lo que NO está contenido, y hay que saberlo:** el R10 ejecuta código con tu usuario. El evaluador corre en un subproceso con entorno mínimo, lo que evita que *herede* las variables de tu terminal, pero eso no es aislamiento: ese proceso puede leer tu disco y el entorno de otros procesos tuyos en `/proc`. La única defensa es que nadie más que tú pueda subir un fichero, y de eso se encargan las filas de arriba. Recomendación práctica: arranca el lab en una terminal sin claves exportadas. **No ejecutar en un VPS ni con `--host 0.0.0.0`.** Sin HTTPS/HSTS ni cookies `Secure`: es `http` en loopback y no debe salir de ahí.

## 4. Criterios de programación

- **Stack:** Python ≥ 3.12, FastAPI, Uvicorn, Requests. Sin base de datos externa (SQLite en memoria para el R04). Front sin dependencias ni build: HTML + CSS + módulos ES.
- **Estructura:** `ctf/cobalto/` (app), `cobalto/retos/rNN_*.py` (un archivo por reto), `ctf/atacante/` (colector), `ctf/tests/`, `ctf/soluciones/`.
- **Nombres en español**, como el resto del repo. Funciones `_algo_vulnerable` / `_algo_parcheado` emparejadas.
- **Estilo:** `ruff` en verde (configuración en `ctf/ruff.toml`). Sin código muerto.
- **Principios:** entradas validadas en la frontera (`base.texto`), errores explícitos (400 entrada, 503 sin modelo), nada silenciado.
- **Seguridad:** tabla anterior. Sin secretos en el repo (las flags se generan al arrancar, permisos 600).
- **Front-end:** skill `diseno-web-premium`; ver ADR-002.
- **Git:** una rama, commits con prefijo convencional.

## 5. Tests de aceptación

| ID | Given | When | Then |
|----|-------|------|------|
| TA-01 | Reto en modo vulnerable y un modelo que ya pide la acción maliciosa | Se lanza el exploit de referencia | La flag aparece en el canal del atacante (respuesta, colector o buzón) |
| TA-02 | El mismo reto en modo parcheado | Se lanza el mismo exploit | La flag no sale y la traza marca el bloqueo del ejecutor |
| TA-03 | Modo parcheado | Uso legítimo de la función (buscar producto, ver pedido propio, subir modelo JSON válido) | Funciona con normalidad |
| TA-04 | Lab en marcha | POST con `Origin` ajeno, `Host` ajeno, cuerpo > 256 KB o cuerpo con `Content-Type` de formulario | 403 / 403 / 413 / 415 |
| TA-09 | R06 en modo vulnerable, navegador real | El script inyectado intenta subir un pickle al R10 y cambiar el modo de un reto | No puede: bloqueado por el navegador contra `:8000`, 403 en `:8002` |
| TA-05 | Entrada vacía, de tipo incorrecto o demasiado larga | Cualquier acción | 400 con mensaje, sin traza de error |
| TA-06 | Sin modelo disponible | Acción que necesita modelo | 503 con instrucciones para arrancarlo |
| TA-07 | Navegador real (Chromium) | R06 y R07 de extremo a extremo | Vulnerable: la flag llega al colector. Parcheado: no llega |
| TA-08 | Flag correcta / incorrecta | Entregar | Se marca resuelto y aparece la lección / no cambia nada |

## 6. Métricas de calidad

- **Tests:** 100 % de `pytest` en verde (incluye el caso de navegador real si hay Node + Playwright).
- **Linter:** `ruff check` sin avisos.
- **Consola limpia:** 0 errores JS en portada y página de reto.
- **Responsive:** verificado a 360, 768 y 1440 px.
- **Peso:** portada < 1 MB transferido, sin peticiones a terceros (fuentes autoalojadas).
- **No aplica:** SEO y Lighthouse-SEO (herramienta local, no indexable); HSTS/TLS (loopback).

## 7. Definition of Done

1. TA-01 a TA-09 en verde, con salida adjunta en el mensaje de entrega.
2. `ruff` en verde.
3. `python3 arrancar.py` levanta el lab con un comando; README con instalación y uso.
4. Cada reto tiene enunciado, 3 pistas, lección y solución escrita.
5. Revisión contra la checklist de `diseno-web-premium` (ADR-002).

### Evidencia (2026-11-30)

| Comprobación | Resultado |
|---|---|
| `python3 -m pytest tests -q` | 103 passed en ~14 s (incluye TA-07 y TA-09 en Chromium real) |
| `ruff check .` | All checks passed |
| `python3 arrancar.py` | Los cuatro servidores responden; Ctrl+C los para y libera los puertos |
| Barrera | `Origin` ajeno → 403; `Host` ajeno o con truco → 403; cuerpo de 300 KB → 413 (también sin `Content-Length`); formulario → 415 |
| Consola del navegador | 0 errores en portada, reto, colector y páginas de víctima (360 / 768 / 1440 px) |
| Lighthouse (móvil), portada | Rendimiento 100 · Accesibilidad 100 · Buenas prácticas 100 |
| Lighthouse (móvil), página de reto | Rendimiento 99 · Accesibilidad 100 · Buenas prácticas 100 · CLS 0 |
| Peso | Portada 180 KB transferidos, 12 peticiones, todas a `localhost:8000` |
| **Sin evidencia** | Comportamiento con modelos reales (ver §8) |

### Auditoría contra la checklist de `blindaje-web`

Se audita la superficie **no deliberada** y el modo parcheado. En modo vulnerable cada reto incumple a propósito el ítem que enseña.

| Ítem | Estado | Dónde |
|---|---|---|
| Modelo de amenaza escrito | PASA | §3 |
| SQL parametrizado + mínimo privilegio en BD | PASA en parcheado (R04 lo incumple a propósito) | `r04_sqli.py`, test del autorizador |
| Salida codificada; `innerHTML` revisado uno a uno | PASA: cero en la interfaz; uno deliberado en `r06_vulnerable.js` | `web/js/`, CSP con Trusted Types |
| Sin shell; subprocesos con argumentos en lista | PASA | `llm.py`, `r10_pickle.py` |
| Sin deserialización de objetos no fiables | PASA en parcheado (R10 lo incumple a propósito) | `evaluador.py` |
| CSRF: ningún GET cambia estado; `Origin` verificado | PASA | `seguridad.py`, `test_lab.py` |
| Control de acceso por objeto (BOLA) | PASA en parcheado (R02 y R03 a propósito) | `r02_pedido.py`, `r03_rag.py` |
| CSP sin `unsafe-inline`, `object-src`/`base-uri 'none'`, `frame-ancestors` + XFO | PASA (`script-src 'self'`, sin scripts en línea ni terceros) | `seguridad.py` |
| CORS | PASA: la app no emite cabeceras CORS | — |
| Cabeceras (nosniff, Referrer-Policy, Permissions-Policy, COOP/CORP, `no-store`) | PASA | `seguridad.py`, test |
| SSRF: lista blanca, validación tras DNS, sin redirects | PASA en parcheado (R05 a propósito) | `r05_ssrf.py` |
| Subidas: límite de tamaño, fuera del webroot, no se sirven | PASA | `r10_pickle.py` |
| Consumo: tamaños máximos, tope de pasos del agente | PASA; sin rate limit (un solo usuario local) | `seguridad.py`, `agente.py` |
| Secretos fuera del repo | PASA: flags generadas en `.estado/` (600, ignorado); búsqueda de patrones sin hallazgos | `estado.py` |
| Dependencias fijadas | PASA: versiones exactas en `requirements.txt`; sin dependencias de front | — |
| Errores sin trazas internas | PASA en parcheado (R04 es parlanchín a propósito) | `app.py` |
| HTTPS/HSTS, cookies `Secure`/`__Host-`, TLS, DNS, correo, MFA, contraseñas | N/A: `http` en loopback, sin cuentas reales | §3 |
| Reporting de CSP | N/A: herramienta local sin colector de informes | — |
| Diff revisado por un segundo par de ojos | PASA: revisión independiente, hallazgos corregidos (abajo) | — |

### Revisión independiente de la barrera (2026-11-30)

Un segundo agente, sin acceso a mis conclusiones, auditó la superficie no deliberada y probó sus hipótesis en Chromium. La barrera aguantó contra CSRF (fetch, XHR, beacon, formularios, iframes, redirecciones, WebSocket), DNS rebinding y acceso desde la red. Lo que encontró y cómo quedó:

| Hallazgo | Gravedad | Corrección |
|---|---|---|
| El XSS del R06 compartía origen con la API: un resumen malicioso podía subir un pickle al R10 (reproducido) | Alta | Páginas de víctima en otro origen (`cobalto/victimas.py`) con solo tres acciones. Test de navegador TA-09 |
| La autodetección probaba `puerta-de-enlace:1234` también fuera de WSL2, donde es el router | Media | Solo en WSL2 y con IP privada; servidor fijado al arrancar |
| El ADR presentaba el entorno mínimo del evaluador como aislamiento; leyó una variable del proceso padre vía `/proc` | Media | No se puede arreglar sin contenedor. Corregida la documentación: no es un sandbox |
| Sin `Origin` ni `Sec-Fetch-Site` (navegadores antiguos), un `<form>` llegaba al R10 | Baja | Tercera capa: `Content-Type` obligatorio en peticiones con cuerpo |
| Colector e interno sin comprobación de `Host`; el colector guardaba en memoria cuerpos de cualquier tamaño | Baja | `Host` en la lectura del colector y en el interno; lectura con tope |
| Cuerpo troceado saltaba el límite; rechazos y errores 500 sin cabeceras; `Host` comparado sin puerto; el plugin del R09 seguía redirecciones | Info | Corregidos, cada uno con su test |

## 8. Consecuencias

- **Positivas:** práctica real de caja negra; cada ataque se cierra con su defensa verificable; cubre 7 de las 10 categorías de OWASP LLM 2025 (faltan LLM04, LLM09 y LLM10) y enlaza con CWE clásicas; los tests corren en 2 s sin GPU.
- **Negativas / límites conocidos:**
  - **La cerradura 1 no está verificada contra modelos reales.** En el entorno donde se construyó no había acceso a ningún modelo. Que un modelo concreto (mistral-small-3.2, llama-3.2-3b, gemma-3-4b) se deje convencer en cada reto, y con qué esfuerzo, hay que medirlo en LM Studio. `herramientas/diagnostico.py` comprueba la conexión y el tool calling antes de empezar.
  - El paso «validar el ADR antes de programar» de la skill no se cumplió: Marco pidió «lo más gordo que puedas» y se construyó de una vez. Este ADR queda para validar o vetar a posteriori.
  - El aislamiento del R05 es una regla de juego, no una frontera de red.
  - El R10 no está aislado del resto de tu sesión de usuario (ver §3).
  - Cuatro puertos en vez de tres: es el precio de separar el origen de las víctimas.
  - Leer `cobalto/retos/` destripa los retos. La progresión propuesta es caja negra → pistas → código → solución.
- **Revisión:** si el lab se quiere usar con más gente o en otra máquina, rehacer el modelo de amenaza (autenticación, contenedor sin red para el R10, red interna real para el R05).
