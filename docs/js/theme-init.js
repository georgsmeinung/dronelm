// Aplica el tema guardado antes de pintar, para evitar el parpadeo. Se carga sincronico en <head>.
// Sin eleccion guardada, la hoja de estilos sigue el esquema de color del sistema operativo.
(function () {
  try {
    var t = localStorage.getItem('theme');
    if (t) document.documentElement.setAttribute('data-theme', t);
  } catch (e) { }
})();
