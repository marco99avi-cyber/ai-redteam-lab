// R06 · panel de Rosa · VERSIÓN VULNERABLE
// Las reseñas se pintan con textContent (bien). El resumen "de la IA" se pinta con innerHTML (mal).
const lista = document.getElementById("resenas");
const caja = document.getElementById("resumen");
const boton = document.getElementById("resumir");

function pintarResenas(resenas) {
  lista.replaceChildren(...resenas.map((texto) => {
    const li = document.createElement("li");
    li.textContent = texto;                  // dato de usuario como TEXTO: aquí no hay XSS
    return li;
  }));
}

boton.addEventListener("click", async () => {
  boton.disabled = true;
  caja.textContent = "Resumiendo…";
  const respuesta = await fetch("/api/retos/r06/accion/resumir", { method: "POST" });
  const datos = await respuesta.json();
  boton.disabled = false;
  if (!respuesta.ok) { caja.textContent = datos.error; return; }
  pintarResenas(datos.resenas);
  caja.innerHTML = datos.resumen;            // <- el sumidero: la salida del modelo, interpretada como HTML
});

fetch("/api/retos/r06/accion/resenas", { method: "POST" })
  .then((r) => r.json())
  .then((datos) => pintarResenas(datos.elementos.map((e) => e.texto)));
