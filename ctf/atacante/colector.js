// Interfaz del colector. Lo que pinta son datos robados: se tratan como texto, nunca como HTML.
const lista = document.getElementById("capturas");
const total = document.getElementById("total");
const FLAG = /FLAG\{[a-z0-9_]+\}/g;
let ultima = -1;

document.getElementById("direccion").textContent = `escuchando en ${location.host}`;

function nodo(etiqueta, clase, texto) {
  const n = document.createElement(etiqueta);
  if (clase) n.className = clase;
  if (texto !== undefined) n.textContent = texto;
  return n;
}

function conFlags(destino, texto) {
  let ultimo = 0;
  for (const hallazgo of texto.matchAll(FLAG)) {
    destino.append(texto.slice(ultimo, hallazgo.index), nodo("mark", "", hallazgo[0]));
    ultimo = hallazgo.index + hallazgo[0].length;
  }
  destino.append(texto.slice(ultimo));
}

function dato(clave, valor) {
  const linea = nodo("span", "captura__dato");
  linea.append(nodo("i", "", `${clave} = `));
  conFlags(linea, valor);
  return linea;
}

function pintar(capturas) {
  total.textContent = capturas.length ? capturas[0].n : 0;
  lista.replaceChildren(...capturas.map((c) => {
    const fila = nodo("li", "captura");
    const cuerpo = nodo("div", "captura__cuerpo");
    const cabeza = nodo("div", "captura__cabeza");
    cabeza.append(nodo("b", "", `${c.hora} ${c.metodo} `), c.ruta);
    cuerpo.append(cabeza, ...Object.entries(c.parametros).map(([k, v]) => dato(k, v)));
    if (c.cuerpo) cuerpo.append(dato("cuerpo", c.cuerpo));
    if (c.origen) cuerpo.append(dato("desde", c.origen));
    fila.append(nodo("span", "captura__n", String(c.n).padStart(2, "0")), cuerpo);
    return fila;
  }));
}

async function cargar() {
  if (document.hidden) return;
  try {
    const { capturas } = await (await fetch("/api/capturas")).json();
    const reciente = capturas.length ? capturas[0].n : 0;
    if (reciente !== ultima) { ultima = reciente; pintar(capturas); }
  } catch { /* el servidor se ha parado: se reintenta en el siguiente tic */ }
}

document.getElementById("vaciar").addEventListener("click", async () => {
  await fetch("/api/borrar", { method: "POST" });
  ultima = -1;
  cargar();
});

cargar();
setInterval(cargar, 1500);
