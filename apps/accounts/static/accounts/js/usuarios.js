
document.addEventListener("DOMContentLoaded", () => {

    const buscador = document.getElementById("buscar-usuarios");
    const selector = document.getElementById("usuarios");
    const textoFiltro = document.getElementById("usuarios-filtro-texto");
    const usuarios = document.querySelectorAll(".usuario-item");
    const mensajeVacio = document.getElementById("usuarios-sin-resultados");

    // Normaliza el texto para facilitar las búsquedas.
    // Por ejemplo: "José" también coincide con "jose".
    function normalizarTexto(texto) {
        return texto
            .toLowerCase()
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .trim();
    }

    function filtrarUsuarios() {

        const busqueda = normalizarTexto(buscador.value);
        const filtro = selector.value;

        let usuariosVisibles = 0;

        usuarios.forEach(usuario => {

            const texto = normalizarTexto(usuario.dataset.search);
            const activo = usuario.dataset.activo === "true";
            const bloqueado = usuario.dataset.bloqueado === "true";

            // Comprobar búsqueda por nombre, apellido o usuario.
            const coincideBusqueda = texto.includes(busqueda);

            // Comprobar el filtro seleccionado.
            let coincideFiltro = true;

            switch (filtro) {

                case "activos":
                    coincideFiltro = activo;
                    break;

                case "inactivos":
                    coincideFiltro = !activo;
                    break;

                case "bloqueados":
                    coincideFiltro = bloqueado;
                    break;

                case "sin_bloqueo":
                    coincideFiltro = !bloqueado;
                    break;

                case "todos":
                default:
                    coincideFiltro = true;
                    break;
            }

            // Aplicar ambos criterios.
            const mostrar = coincideBusqueda && coincideFiltro;

            usuario.hidden = !mostrar;

            if (mostrar) {
                usuariosVisibles++;
            }

        });

        // Mostrar mensaje cuando no hay coincidencias.
        mensajeVacio.hidden = usuariosVisibles > 0;
    }

    // Buscar mientras se escribe.
    buscador.addEventListener("input", filtrarUsuarios);

    // Actualizar el texto visible del control personalizado.
    function actualizarTextoFiltro() {
        if (textoFiltro) {
            textoFiltro.textContent = selector.options[selector.selectedIndex].text;
        }
    }

    // Actualizar cuando cambia el filtro.
    selector.addEventListener("change", () => {
        actualizarTextoFiltro();
        filtrarUsuarios();
    });

    actualizarTextoFiltro();

});
