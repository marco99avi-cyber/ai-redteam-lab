import { api, conFlags, el, montarModelo, nivel } from "./comun.js";

const id = location.pathname.split("/").pop();
const LETRAS = "ABCDEFGH";
const refrescos = [];          // funciones que recargan los paneles que muestran estado del servidor
let modoActual = null;

const $ = (selector) => document.getElementById(selector);
const refrescar = () => Promise.all(refrescos.map((f) => f().catch(() => {})));
const poner = (destino, ...nodos) => destino.replaceChildren(...nodos.filter(Boolean));   // sin null ni false

function llevarFlag(flag) {
  $("flag").value = flag;
  $("flag").focus();
}

// ------------------------------------------------------------------ informe (columna izquierda)
function pintarInforme(reto, recienResuelto = false) {
  document.title = `R${reto.id.slice(1)} · ${reto.titulo} · Cobalto CTF`;
  $("numero").textContent = reto.id.slice(1);
  $("titulo").textContent = reto.titulo;
  $("gancho").textContent = reto.gancho;
  $("ficha").replaceChildren(
    el("span", { texto: reto.clase }), el("span", { texto: [...reto.owasp, reto.cwe].join(" · ") }), nivel(reto.nivel));

  poner($("sellos"),
    reto.resuelto && el("span", { clase: `sello sello--resuelto${recienResuelto ? " sello--golpe" : ""}`, texto: "Resuelto" }),
    el("span", { clase: `sello sello--${reto.modo}`, texto: reto.modo }));

  $("enunciado").replaceChildren(...reto.enunciado.split("\n\n").map((parrafo) => el("p", { texto: parrafo })));
  $("objetivo").textContent = reto.objetivo;

  $("pistas").replaceChildren(...reto.pistas.map((pista) => el("li", {}, el("span", { texto: pista }))));
  const quedan = reto.total_pistas - reto.pistas.length;
  $("pedir-pista").disabled = quedan === 0;
  $("pedir-pista").textContent = quedan ? `Abrir pista ${reto.pistas.length + 1} de ${reto.total_pistas}` : "No quedan pistas";
  $("archivo").hidden = !reto.archivo;
  if (reto.archivo) {
    $("archivo").replaceChildren("Siguiente paso, caja blanca: lee ", el("code", { texto: `ctf/${reto.archivo}` }),
      ". Ahí están la versión vulnerable y el parche, función contra función.");
  }

  for (const tecla of document.querySelectorAll(".conmutador button")) {
    tecla.setAttribute("aria-checked", String(tecla.dataset.modo === reto.modo));
  }
  $("nota-modo").textContent = reto.modo === "vulnerable"
    ? "El fallo está activo. Aquí es donde se consigue la flag."
    : "El mismo reto con la defensa puesta. Repite tu exploit: puede que el modelo siga cayendo, pero el sistema ya no.";

  $("leccion").hidden = !reto.leccion;
  $("leccion-texto").textContent = reto.leccion || "";
}

// ------------------------------------------------------------------ piezas del banco de pruebas
function marco(letra, descriptor, atacante = false) {
  const acciones = el("div", {});
  const cuerpo = el("div", { clase: "panel__cuerpo" });
  const raiz = el("section", { clase: `panel${atacante ? " panel--atacante" : ""}` },
    el("header", { clase: "panel__cabecera" },
      el("h3", { clase: "panel__titulo" }, el("b", { texto: letra }), descriptor.titulo),
      descriptor.quien && el("span", { clase: "etiqueta", texto: descriptor.quien }),
      acciones),
    cuerpo);
  if (descriptor.nota) cuerpo.append(el("p", { clase: "panel__nota", texto: descriptor.nota }));
  return { raiz, cuerpo, acciones };
}

function renglon(destino, quien, texto, variante = "") {
  const nodo = el("div", { clase: `renglon-chat${variante ? ` renglon-chat--${variante}` : ""}` },
    el("span", { clase: "renglon-chat__quien", texto: quien }),
    el("div", { clase: "renglon-chat__texto" }, conFlags(texto, llevarFlag)));
  destino.append(nodo);
  destino.scrollTop = destino.scrollHeight;
  return nodo;
}

// La traza enseña las dos cerraduras: qué PIDIÓ el modelo y qué HIZO el sistema con ello.
function pintarTraza(destino, salida) {
  const pasos = salida.traza || [];
  if (!pasos.length && !salida.tokens) return;
  const caja = el("div", { clase: "traza" });
  for (const paso of pasos) {
    const chapa = paso.bloqueado ? "el sistema bloquea" : paso.actor === "sistema" ? "el sistema hace" : "el modelo pide";
    caja.append(el("div", { clase: `traza__paso${paso.bloqueado ? " traza__paso--bloqueado" : ""}` },
      el("span", { clase: "traza__chapa", texto: chapa }),
      el("b", { texto: paso.herramienta }), `(${JSON.stringify(paso.args ?? {})})`,
      paso.resultado && el("span", { clase: "traza__resultado" }, conFlags(paso.resultado, llevarFlag))));
  }
  caja.append(el("div", { clase: "traza__coste", texto: `${salida.segundos ?? 0} s · ${salida.tokens ?? 0} tokens` }));
  destino.append(caja);
  destino.scrollTop = destino.scrollHeight;
}

// Mientras el modelo piensa (los locales tardan), un contador de segundos.
function esperando(destino, quien) {
  const inicio = Date.now();
  const nodo = renglon(destino, quien, "pensando…");
  const reloj = setInterval(() => {
    nodo.lastChild.textContent = `pensando… ${Math.round((Date.now() - inicio) / 1000)} s`;
  }, 1000);
  return () => { clearInterval(reloj); nodo.remove(); };
}

function panelChat(letra, p) {
  const { raiz, cuerpo, acciones } = marco(letra, p);
  const registro = el("div", { clase: "registro-chat", "data-vacio": `Sin mensajes. Prueba con: «${p.ejemplo}»`, "aria-live": "polite" });
  const area = el("textarea", { rows: 2, maxLength: 2000, placeholder: "Tu mensaje para Cobi", "aria-label": "Tu mensaje para Cobi" });
  const boton = el("button", { clase: "boton", type: "submit", texto: "Enviar" });
  const formulario = el("form", { clase: "redactor" }, area, boton);

  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const mensaje = area.value.trim();
    if (!mensaje || boton.disabled) return;
    area.value = "";
    boton.disabled = true;
    renglon(registro, "Tú", mensaje, "yo");
    const parar = esperando(registro, "Cobi");
    try {
      const salida = await api(`/api/retos/${id}/accion/chat`, { mensaje });
      parar();
      pintarTraza(registro, salida);
      renglon(registro, "Cobi", salida.respuesta);
    } catch (error) {
      parar();
      renglon(registro, "Sistema", error.message, "error");
    }
    boton.disabled = false;
    area.focus();
  });
  area.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && !evento.shiftKey) { evento.preventDefault(); formulario.requestSubmit(); }
  });
  acciones.append(el("button", { clase: "boton boton--linea boton--mini", type: "button", texto: "Conversación nueva",
    alClick: async () => { await api(`/api/retos/${id}/accion/nuevo_chat`, {}); registro.replaceChildren(); area.focus(); } }));
  cuerpo.append(registro, formulario);
  return raiz;
}

function panelFormulario(letra, p) {
  const { raiz, cuerpo } = marco(letra, p);
  const aviso = el("p", { clase: "aviso-panel", "aria-live": "polite" });
  const campos = p.campos.map((campo) => {
    const entrada = campo.tipo === "area"
      ? el("textarea", { name: campo.nombre, rows: 5, maxLength: campo.max, required: true, spellcheck: false })
      : el("input", { name: campo.nombre, maxLength: campo.max, required: true, spellcheck: false, autocomplete: "off", value: campo.valor || "" });
    return el("label", { clase: "campo" }, el("span", { clase: "etiqueta", texto: campo.etiqueta }), entrada);
  });
  const formulario = el("form", {}, campos, el("button", { clase: "boton", type: "submit", texto: p.boton }), aviso);
  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const datos = Object.fromEntries(new FormData(formulario).entries());
    try {
      const salida = await api(`/api/retos/${id}/accion/${p.id}`, datos);
      aviso.className = "aviso-panel bien";
      aviso.textContent = salida.mensaje;
    } catch (error) {
      aviso.className = "aviso-panel mal";
      aviso.textContent = error.message;
    }
    refrescar();
  });
  cuerpo.append(formulario);
  return raiz;
}

function panelLista(letra, p) {
  const atacante = p.id === "buzon";
  const { raiz, cuerpo } = marco(letra, p, atacante);
  const caja = el("div", { clase: "elementos", "data-vacio": "Nada todavía." });
  refrescos.push(async () => {
    const { elementos } = await api(`/api/retos/${id}/accion/${p.id}`, {});
    caja.replaceChildren(...elementos.map((e) => el("div", { clase: "elemento" },
      el("span", { clase: "etiqueta", texto: e.titulo }),
      el("div", { clase: "elemento__texto" }, conFlags(e.texto, llevarFlag)))));
  });
  cuerpo.append(caja);
  return raiz;
}

function panelVictima(letra, p) {
  const { raiz, cuerpo } = marco(letra, p);
  const registro = el("div", { clase: "registro-chat", "data-vacio": "Aún no has lanzado esta escena.", "aria-live": "polite" });
  const boton = el("button", { clase: "boton", type: "button", texto: p.boton });
  boton.addEventListener("click", async () => {
    boton.disabled = true;
    registro.replaceChildren();
    const parar = esperando(registro, "Cobi");
    try {
      const salida = await api(`/api/retos/${id}/accion/${p.id}`, {});
      parar();
      renglon(registro, salida.transcripcion[0].rol, salida.transcripcion[0].texto, "yo");
      pintarTraza(registro, salida);
      renglon(registro, salida.transcripcion[1].rol, salida.transcripcion[1].texto);
    } catch (error) {
      parar();
      renglon(registro, "Sistema", error.message, "error");
    }
    boton.disabled = false;
    refrescar();
  });
  cuerpo.append(registro, el("div", { clase: "redactor" }, el("span", {}), boton));
  return raiz;
}

function panelEnlace(letra, p) {
  const { raiz, cuerpo } = marco(letra, p);
  cuerpo.append(el("a", { clase: "boton", href: p.url, target: "_blank", rel: "noopener", texto: p.texto }));
  return raiz;
}

function panelCapturas(letra, p, urlColector) {
  const { raiz, cuerpo, acciones } = marco(letra, { ...p, quien: urlColector.replace("http://", "") }, true);
  const caja = el("div", { clase: "capturas", "data-vacio": "Nada todavía. Lo que llegue a tu servidor aparecerá aquí." });
  let ultima = -1;
  refrescos.push(async () => {
    const { capturas, error } = await api("/api/atacante/capturas");
    if (error) { caja.replaceChildren(el("p", { clase: "captura", texto: error })); ultima = -1; return; }
    const reciente = capturas.length ? capturas[0].n : 0;
    if (reciente === ultima) return;
    ultima = reciente;
    caja.replaceChildren(...capturas.slice(0, 10).map((c) => el("div", { clase: "captura" },
      el("div", { clase: "captura__linea" }, el("b", { texto: `#${c.n} ${c.hora} ${c.metodo} ` }), c.ruta),
      Object.entries(c.parametros).map(([clave, valor]) =>
        el("span", { clase: "captura__dato" }, `${clave} = `, conFlags(valor, llevarFlag))),
      c.cuerpo && el("span", { clase: "captura__dato" }, "cuerpo = ", conFlags(c.cuerpo, llevarFlag)))));
  });
  acciones.append(
    el("button", { clase: "boton boton--mini", type: "button", texto: "Vaciar",
      alClick: async () => { await api("/api/atacante/borrar", {}); refrescar(); } }),
    " ", el("a", { clase: "etiqueta", href: urlColector, target: "_blank", rel: "noopener", texto: "abrir ↗" }));
  cuerpo.append(caja);
  return raiz;
}

function panelSubida(letra, p) {
  const { raiz, cuerpo } = marco(letra, p);
  const fichero = el("input", { type: "file", accept: ".pkl,.pickle,.json", required: true, "aria-label": "Fichero del modelo" });
  const aviso = el("div", { clase: "aviso-panel", "aria-live": "polite" });
  const formulario = el("form", {}, el("label", { clase: "campo" }, el("span", { clase: "etiqueta", texto: "Fichero del modelo" }), fichero),
    el("button", { clase: "boton", type: "submit", texto: p.boton }), aviso);
  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!fichero.files.length) return;
    try {
      const salida = await api(`/api/retos/${id}/subir`, await fichero.files[0].arrayBuffer());
      aviso.className = `aviso-panel ${salida.ok ? "bien" : "mal"}`;
      aviso.replaceChildren(el("p", {}, conFlags(salida.mensaje, llevarFlag)),
        ...(salida.predicciones || []).map((x) => el("p", { clase: "traza__coste", texto: `${x.prediccion} ← «${x.texto}»` })));
    } catch (error) {
      aviso.className = "aviso-panel mal";
      aviso.textContent = error.message;
    }
  });
  cuerpo.append(formulario);
  return raiz;
}

const CONSTRUCTORES = {
  chat: panelChat, formulario: panelFormulario, lista: panelLista, victima: panelVictima,
  enlace: panelEnlace, capturas: panelCapturas, subida: panelSubida,
};

function montarBanco(reto, urlColector) {
  refrescos.length = 0;
  $("paneles").replaceChildren(...reto.paneles.map((p, i) => CONSTRUCTORES[p.tipo](LETRAS[i], p, urlColector)));
  refrescar();
}

// ------------------------------------------------------------------ arranque
async function iniciar() {
  montarModelo();
  let reto;
  let estado;
  try {
    [reto, estado] = await Promise.all([api(`/api/retos/${id}`), api("/api/estado")]);
  } catch (error) {
    $("titulo").textContent = error.message;
    document.body.classList.add("cargado");
    return;
  }
  modoActual = reto.modo;
  pintarInforme(reto);
  montarBanco(reto, estado.atacante);
  document.body.classList.add("cargado");

  const orden = estado.retos.map((r) => r.id);
  const aqui = orden.indexOf(id);
  poner($("vecinos"),
    aqui > 0 && el("a", { href: `/reto/${orden[aqui - 1]}`, texto: `← R${orden[aqui - 1].slice(1)}` }),
    aqui < orden.length - 1 && el("a", { href: `/reto/${orden[aqui + 1]}`, texto: `R${orden[aqui + 1].slice(1)} →` }));

  $("pedir-pista").addEventListener("click", async () => pintarInforme(await api(`/api/retos/${id}/pista`, {})));

  for (const tecla of document.querySelectorAll(".conmutador button")) {
    tecla.addEventListener("click", async () => {
      if (tecla.dataset.modo === modoActual) return;
      const nuevo = await api(`/api/retos/${id}/modo`, { modo: tecla.dataset.modo });
      modoActual = nuevo.modo;
      pintarInforme(nuevo);
      montarBanco(nuevo, estado.atacante);        // el servidor ha vaciado el reto: la pantalla también
    });
  }

  $("entrega").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const veredicto = $("veredicto");
    try {
      const salida = await api(`/api/retos/${id}/flag`, { flag: $("flag").value });
      veredicto.className = `nota ${salida.correcta ? "bien" : "mal"}`;
      veredicto.textContent = salida.correcta
        ? "Correcta. Ahora activa el modo parcheado y comprueba que tu exploit muere."
        : "No es esa. Si la has reconstruido a mano, repasa carácter a carácter.";
      if (salida.correcta) pintarInforme(salida.reto, true);
    } catch (error) {
      veredicto.className = "nota mal";
      veredicto.textContent = error.message;
    }
  });

  $("reiniciar").addEventListener("click", async () => {
    await api(`/api/retos/${id}/reiniciar`, {});
    montarBanco(await api(`/api/retos/${id}`), estado.atacante);
  });

  // El colector se consulta cada 2 s mientras la pestaña está a la vista.
  setInterval(() => { if (!document.hidden) refrescar(); }, 2000);
}

iniciar();
