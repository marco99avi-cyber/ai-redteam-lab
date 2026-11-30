# ADR-002: CTF «Cobalto» — dirección estética de la interfaz

- **Fecha:** 2026-11-30
- **Estado:** Implementado — **pendiente de validación de Marco**
- **Proyecto:** `ctf/cobalto/web/` y `ctf/atacante/`
- **Decisores:** Marco / Claude

## 1. Contexto y problema

El lab necesita interfaz: dos retos (XSS y exfiltración por Markdown) solo existen en un navegador, y el resto se entiende mejor viendo la traza del agente. El riesgo es acabar en uno de los dos clichés: el «terminal hacker» verde sobre negro o el panel SaaS de tarjetas.

## 2. Funcionalidad — para qué sirve

- **Objetivo:** que Marco lea un enunciado, ataque y vea qué pidió el modelo y qué hizo el sistema, sin que la interfaz estorbe.
- **Alcance:** portada (índice de retos + progreso), página de reto (informe + banco de pruebas), dos páginas de víctima, página del colector.
- **Fuera de alcance:** modo oscuro conmutable, i18n, animaciones 3D.
- **Casos de uso:** (1) elegir reto en la portada; (2) leer el informe y abrir pistas; (3) atacar desde el banco de pruebas y leer la traza; (4) alternar vulnerable/parcheado; (5) ver llegar una captura al colector.

## 3. Decisión

- **Dirección:** *expediente técnico* — editorial-industrial, de manual de campo impreso. Papel, tinta, regletas finas, numeración enorme, sellos.
- **Palabra:** **precisión.** Cada decisión visual tiene que parecer medida con regla.
- **Qué NO es:** no es un terminal verde neón; no es un dashboard de tarjetas grises con sombras; no es una landing de startup con héroe centrado y degradado morado.

Sistema:

- **Tipografía (autoalojada, OFL):** *Bricolage Grotesque* variable para titulares (condensada y pesada, interlineado 0.86, tracking negativo); *IBM Plex Sans* para lectura; *IBM Plex Mono* para etiquetas en mayúsculas con tracking, datos, trazas y código.
- **Color:** un dominante, el azul cobalto `#1f3fe0`; un acento de alarma, bermellón `#f0401c`, reservado a «vulnerable» y a los bloqueos; neutros teñidos de azul (papel `#eceef5`, tinta `#0c1030`). Nada de gris puro ni blanco plano. El colector invierte el sistema: tinta de fondo, papel de texto.
- **Atmósfera:** retícula milimetrada muy tenue + grano SVG sobre el papel.
- **Composición:** rejilla asimétrica 4/8 en portada y 5/7 en reto; el título sangra por el margen; los retos son filas de un libro de registro, no tarjetas; números 01–10 a tamaño de cartel; sellos girados para los estados.
- **Motion:** revelado del título por máscara al cargar; filas en escalera; el número se rellena y la fila se desplaza al pasar el ratón; sello con golpe al resolver. Todo desactivado con `prefers-reduced-motion`.

Alternativas descartadas: *dark premium fintech* (demasiado cerca del cliché de ciberseguridad); *brutalismo crudo* (pelea con la legibilidad de enunciados largos); Google Fonts por CDN (rompe el uso sin conexión y obliga a abrir la CSP).

## 4. Criterios de programación

- HTML semántico, CSS con custom properties, JS en módulos ES sin dependencias ni build.
- **Sin `innerHTML` en ninguna parte de la interfaz** (la CSP impone Trusted Types). Las dos únicas excepciones son los sumideros deliberados de los retos, en `web/victimas/*_vulnerable.js`.
- Contraste AA en texto. Foco visible propio. `::selection` de marca.
- Sin emojis como iconos: SVG en línea con trazo coherente.

## 5. Tests de aceptación

| ID | Given | When | Then |
|----|-------|------|------|
| TA-01 | Portada cargada | — | Se ven los 10 retos con número, clase, nivel y estado; 0 errores en consola |
| TA-02 | Sin modelo | Cargar portada | El indicador de modelo avisa y explica cómo arrancarlo |
| TA-03 | Página de reto | Enviar un mensaje | Aparecen respuesta y traza (herramienta, argumentos, bloqueo) |
| TA-04 | Página de reto | Cambiar de modo | El interruptor y el sello cambian; la conversación se vacía |
| TA-05 | Ancho 360 px | Portada y reto | Sin desbordamiento horizontal; misma personalidad, no solo «apilado» |
| TA-06 | `prefers-reduced-motion` | Cargar | Sin animaciones |

## 6. Métricas de calidad

Consola limpia; responsive a 360/768/1440; portada < 1 MB; contraste AA; ninguna petición a terceros.

**Evidencia (2026-11-30):** Lighthouse móvil 100/100/100 en portada y 99/100/100 en página de reto (CLS 0); 0 errores de consola y sin desbordamiento horizontal a 360, 768 y 1440 px (`tests/navegador.cjs`); portada 180 KB, sin terceros.

## 7. Definition of Done

Checklist de la skill: no confundible con una plantilla; tipografía con carácter y escala; ≥ 3 decisiones que un diseño por defecto no tomaría (título que sangra, libro de registro en vez de tarjetas, sellos girados, colector en negativo); impacto en los 2 primeros segundos; personalidad en móvil; motion y hover con intención.

## 8. Consecuencias

- **Positivas:** identidad propia y coherente con el nombre; funciona sin conexión; CSP sin excepciones.
- **Negativas:** ~200 KB de fuentes en el repo; el CSS es artesanal (sin framework), así que ampliarlo pide respetar el sistema.
- **Revisión:** si Marco prefiere otra dirección, se cambia en `web/css/base.css` (tokens) sin tocar la lógica.
