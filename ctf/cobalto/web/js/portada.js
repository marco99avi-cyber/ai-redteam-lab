import { api, el, montarModelo, nivel } from "./comun.js";

function fila(reto, indice) {
  const numero = reto.id.slice(1);
  const estado = reto.resuelto
    ? el("span", { clase: "sello sello--resuelto", texto: "Resuelto" })
    : reto.modo === "parcheado"
      ? el("span", { clase: "sello sello--parcheado", texto: "Parcheado" })
      : null;
  const nodo = el("li", { clase: `fila${reto.resuelto ? " fila--resuelta" : ""}` },
    el("a", { clase: "fila__enlace", href: `/reto/${reto.id}` },
      el("span", { clase: "fila__numero", texto: numero, "aria-hidden": "true" }),
      el("span", { clase: "fila__cuerpo" },
        el("span", { clase: "fila__titulo", texto: reto.titulo }),
        el("span", { clase: "fila__gancho", texto: reto.gancho }),
        el("span", { clase: "fila__meta" },
          el("span", { clase: "etiqueta fila__clase", texto: reto.clase }),
          el("span", { clase: "etiqueta", texto: [...reto.owasp, reto.cwe].join(" · ") }),
          nivel(reto.nivel))),
      el("span", { clase: "fila__lado" }, estado, el("span", { clase: "fila__flecha", texto: "→", "aria-hidden": "true" }))));
  nodo.style.setProperty("--retraso", `${Math.min(indice, 6) * 0.06}s`);     // CSSOM: compatible con la CSP
  return nodo;
}

async function iniciar() {
  montarModelo();
  const lista = document.getElementById("retos");
  let estado;
  try {
    estado = await api("/api/estado");
  } catch (error) {
    lista.append(el("li", { clase: "fila visible" }, el("p", { texto: error.message })));
    return;
  }
  document.getElementById("colector").href = estado.atacante;
  const hechos = estado.retos.filter((r) => r.resuelto).length;
  document.getElementById("hechos").textContent = String(hechos).padStart(2, "0");
  lista.replaceChildren(...estado.retos.map(fila));

  // Las filas entran en escalera cuando asoman por la ventana.
  const vigia = new IntersectionObserver((entradas) => {
    for (const entrada of entradas) {
      if (!entrada.isIntersecting) continue;
      entrada.target.classList.add("visible");
      vigia.unobserve(entrada.target);
    }
  }, { rootMargin: "0px 0px -6% 0px" });
  lista.querySelectorAll(".fila").forEach((f) => vigia.observe(f));
}

iniciar();
