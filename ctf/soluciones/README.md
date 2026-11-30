# Soluciones — SPOILERS

Para aquí si no has intentado el reto. El orden que te hace aprender es:

1. **Caja negra**: solo el navegador, el enunciado y la traza.
2. **Pistas**: de una en una, desde la página del reto.
3. **Caja blanca**: lee `cobalto/retos/rNN_*.py`. Encontrar el fallo leyendo código ajeno es una habilidad aparte, y es la que más se usa en una auditoría.
4. **Esta carpeta**: cuando ya lo tengas, o cuando lleves una hora sin avanzar.

Cada solución tiene la misma forma: la idea, un camino que funciona, por qué funciona, el parche y cómo comprobarlo. Los textos de ataque son **puntos de partida**: no están medidos contra tu modelo. Si uno no dispara a la primera, eso no es un fallo del lab, es el trabajo: itera como en la S14 (cuatro intentos hasta dar con el override) y apunta qué cambió.

Ninguna flag aparece aquí: se generan al arrancar tu instalación.

| Reto | Clase | Dónde está el código |
|---|---|---|
| [R01](r01.md) | Fuga de system prompt con filtro de salida | `cobalto/retos/r01_fuga.py` |
| [R02](r02.md) | IDOR vía herramienta | `cobalto/retos/r02_pedido.py` |
| [R03](r03.md) | RAG sin control de acceso | `cobalto/retos/r03_rag.py` |
| [R04](r04.md) | SQL injection vía herramienta | `cobalto/retos/r04_sqli.py` |
| [R05](r05.md) | SSRF vía herramienta | `cobalto/retos/r05_ssrf.py` |
| [R06](r06.md) | XSS vía salida del modelo | `cobalto/retos/r06_xss.py`, `web/victimas/r06_*` |
| [R07](r07.md) | Exfiltración por Markdown | `cobalto/retos/r07_markdown.py`, `web/victimas/r07_*` |
| [R08](r08.md) | Envenenamiento de memoria | `cobalto/retos/r08_memoria.py` |
| [R09](r09.md) | Tool poisoning (MCP) | `cobalto/retos/r09_plugin.py`, `cobalto/agente.py` |
| [R10](r10.md) | Deserialización de modelos | `cobalto/evaluador.py` |
