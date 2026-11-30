// R07 · VERSIÓN PARCHEADA: solo se pintan imágenes servidas por la propia tienda.
// (Segunda capa, en victimas.py: la CSP de esta página lleva img-src 'self'.)
montarChat((url) => new URL(url, location.href).origin === location.origin);
