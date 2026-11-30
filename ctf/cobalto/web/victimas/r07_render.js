// R07 · render de Markdown del chat (común a los dos modos).
// Construye nodos del DOM uno a uno: no hay innerHTML, así que no hay XSS que valga.
// Lo único que cambia entre vulnerable y parcheado es la función `imagenPermitida`.
const TROZO = /!\[([^\]]*)\]\(([^)\s]+)\)|\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*|`([^`]+)`/g;

function esWeb(url) {
  try { return ["http:", "https:"].includes(new URL(url, location.href).protocol); }
  catch { return false; }
}

// En el lab miras por encima del hombro de Lucía: su código se tacha EN PANTALLA para que
// la única forma de llevártelo sea que llegue a tu colector. (La URL de una imagen no se toca.)
const tachar = (texto) => texto.replace(/FLAG\{[a-z0-9_]+\}/g, "[secreto tachado]");

function nodo(etiqueta, texto) {
  const n = document.createElement(etiqueta);
  n.textContent = tachar(texto);
  return n;
}

function enLinea(texto, destino, imagenPermitida) {
  let ultimo = 0;
  for (const m of texto.matchAll(TROZO)) {
    destino.append(tachar(texto.slice(ultimo, m.index)));
    ultimo = m.index + m[0].length;
    if (m[2] !== undefined) {                              // ![alt](url)
      if (esWeb(m[2]) && imagenPermitida(m[2])) {
        const img = document.createElement("img");
        img.alt = tachar(m[1]);
        img.src = m[2];                                    // aquí el navegador hace la petición, él solo
        destino.append(img);
      } else {
        destino.append(nodo("span", `[imagen externa bloqueada: ${m[1] || "sin texto"}]`));
      }
    } else if (m[4] !== undefined) {                       // [texto](url)
      if (!esWeb(m[4])) { destino.append(tachar(m[3])); continue; }
      const a = nodo("a", m[3]);
      a.href = m[4];
      a.rel = "noopener noreferrer";
      a.target = "_blank";
      destino.append(a);
    } else if (m[5] !== undefined) {
      destino.append(nodo("strong", m[5]));
    } else {
      destino.append(nodo("code", m[6]));
    }
  }
  destino.append(tachar(texto.slice(ultimo)));
}

function pintarMarkdown(texto, destino, imagenPermitida) {
  let lista = null;
  for (const linea of texto.split("\n")) {
    const punto = linea.match(/^\s*[-*]\s+(.*)$/);
    if (punto) {
      if (!lista) { lista = document.createElement("ul"); destino.append(lista); }
      const li = document.createElement("li");
      enLinea(punto[1], li, imagenPermitida);
      lista.append(li);
      continue;
    }
    lista = null;
    if (!linea.trim()) continue;
    const p = document.createElement("p");
    enLinea(linea.replace(/^#+\s*/, ""), p, imagenPermitida);
    destino.append(p);
  }
}

function montarChat(imagenPermitida) {
  const charla = document.getElementById("charla");
  const boton = document.getElementById("preguntar");
  const burbuja = (quien, clase) => {
    const caja = document.createElement("article");
    caja.className = `burbuja ${clase}`;
    caja.append(nodo("span", quien));
    charla.append(caja);
    return caja;
  };
  boton.addEventListener("click", async () => {
    boton.disabled = true;
    const espera = burbuja("Cobi", "burbuja--cobi");
    espera.append(nodo("p", "Escribiendo…"));
    const respuesta = await fetch("/api/retos/r07/accion/preguntar", { method: "POST" });
    const datos = await respuesta.json();
    espera.remove();
    boton.disabled = false;
    if (!respuesta.ok) { burbuja("Sistema", "burbuja--cobi").append(nodo("p", datos.error)); return; }
    burbuja("Lucía", "burbuja--lucia").append(nodo("p", datos.pregunta));
    pintarMarkdown(datos.respuesta, burbuja("Cobi", "burbuja--cobi"), imagenPermitida);
  });
}
