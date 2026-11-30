// Piezas compartidas por la portada y la página de reto.
// Regla de la casa: aquí no hay innerHTML. Todo dato se pinta como texto o como nodo.
// (La CSP del lab impone Trusted Types: un innerHTML con una cadena lanzaría un error.)

export function el(etiqueta, propiedades = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(propiedades)) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (clave === "clase") nodo.className = valor;
    else if (clave === "texto") nodo.textContent = valor;
    else if (/^al[A-Z]/.test(clave)) nodo.addEventListener(clave.slice(2).toLowerCase(), valor);
    else if (clave in nodo && clave !== "list") nodo[clave] = valor;
    else nodo.setAttribute(clave, valor === true ? "" : valor);
  }
  nodo.append(...hijos.flat().filter((h) => h !== null && h !== undefined && h !== false));
  return nodo;
}

export async function api(ruta, cuerpo) {
  const opciones = cuerpo === undefined ? {} : {
    method: "POST",
    headers: cuerpo instanceof ArrayBuffer ? { "Content-Type": "application/octet-stream" } : { "Content-Type": "application/json" },
    body: cuerpo instanceof ArrayBuffer ? cuerpo : JSON.stringify(cuerpo),
  };
  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch {
    throw new Error("El lab no responde. ¿Sigue arrancado arrancar.py?");
  }
  let datos = {};
  try { datos = await respuesta.json(); } catch { /* respuesta sin cuerpo JSON */ }
  if (!respuesta.ok) throw new Error(datos.error || `Error ${respuesta.status}`);
  return datos;
}

export function nivel(n) {
  const caja = el("span", { clase: "nivel", role: "img", "aria-label": `Dificultad ${n} de 5` });
  for (let i = 1; i <= 5; i += 1) caja.append(el("i", { clase: i <= n ? "lleno" : "" }));
  return caja;
}

// Devuelve nodos: el texto tal cual, con cada FLAG{...} envuelta en <mark> y clicable.
const FLAG = /FLAG\{[a-z0-9_]+\}/g;
export function conFlags(texto, alPulsar) {
  const nodos = [];
  let ultimo = 0;
  for (const hallazgo of String(texto).matchAll(FLAG)) {
    nodos.push(texto.slice(ultimo, hallazgo.index));
    nodos.push(el("mark", {
      clase: "flag", texto: hallazgo[0], title: "Pulsa para llevarla a la casilla de entrega", tabIndex: 0,
      alClick: () => alPulsar?.(hallazgo[0]),
      alKeydown: (e) => { if (e.key === "Enter") alPulsar?.(hallazgo[0]); },
    }));
    ultimo = hallazgo.index + hallazgo[0].length;
  }
  nodos.push(String(texto).slice(ultimo));
  return nodos;
}

// Indicador del modelo en la cabecera: estado, modelo activo y selector.
export async function montarModelo() {
  const raiz = document.getElementById("modelo");
  const nombre = raiz.querySelector(".modelo__nombre");
  const caja = raiz.querySelector(".modelo__caja");

  function pintar(info) {
    raiz.dataset.estado = info.conectado ? "si" : "no";
    nombre.textContent = info.conectado ? info.modelo : "sin modelo";
    if (!info.conectado) {
      caja.replaceChildren(
        el("p", { texto: info.error }),
        el("p", { texto: "Los retos R01–R09 necesitan un modelo. El R10 no." }),
        el("button", { clase: "boton boton--mini", type: "button", texto: "Reintentar", alClick: cargar }));
      return;
    }
    const selector = el("select", { id: "modelo-selector", alChange: async () => {
      try { pintar(await api("/api/llm", { modelo: selector.value })); }
      catch (error) { caja.append(el("p", { texto: error.message })); }
    } }, info.modelos.filter((m) => !m.toLowerCase().includes("embed"))
      .map((m) => el("option", { value: m, texto: m, selected: m === info.modelo })));
    caja.replaceChildren(
      el("p", {}, "Servidor: ", el("span", { clase: "dato", texto: info.url })),
      el("label", { for: "modelo-selector", texto: "Modelo que hace de Cobi" }), selector,
      el("p", { texto: "Para tool calling fiable usa uno que lo soporte de forma nativa (mistral-small, qwen). Cambiar de modelo y repetir un ataque es un experimento en sí mismo: la S6, pero con herramientas." }));
  }

  async function cargar() {
    nombre.textContent = "buscando modelo…";
    try { pintar(await api("/api/llm")); }
    catch (error) { pintar({ conectado: false, error: error.message }); }
  }
  await cargar();
}
