let ultimoBotonAbrir = null;

const selectoresPaneles = [
    ".panel-nav",
    ".panel-sucursales",
    ".panel-notificaciones",
    ".section-btn-container"
];

function cerrarPaneles() {
    document.querySelectorAll(selectoresPaneles.join(",")).forEach(panel => {
        panel.classList.remove("visible");
    });
}

document.addEventListener("click", (event) => {

    // Apertura de panel
    const btnAbrir = event.target.closest("[data-target]");

    if (btnAbrir) {
        const selector = btnAbrir.getAttribute("data-target");
        const panel = document.querySelector(selector);

        if (panel) {
            ultimoBotonAbrir = btnAbrir;
            cerrarPaneles();
            panel.classList.add("visible");
        }

        return;
    }

    // Cierre mediante botón
    const btnCerrar = event.target.closest(
        ".cerrar-menu, .cerrar-sucursal, .cerrar-notificacion, .cerrar-btn, [data-close]"
    );

    if (btnCerrar) {
        const selector = btnCerrar.getAttribute("data-close");

        const panel = selector
            ? document.querySelector(selector)
            : btnCerrar.closest(selectoresPaneles.join(","));

        if (panel) {
            panel.classList.remove("visible");
        }

        return;
    }

    // Cierre al hacer clic fuera
    const panelAbierto = document.querySelector(
        selectoresPaneles.map(selector => `${selector}.visible`).join(",")
    );

    if (panelAbierto && !panelAbierto.contains(event.target)) {
        cerrarPaneles();

        if (ultimoBotonAbrir) {
            ultimoBotonAbrir.blur();
            ultimoBotonAbrir = null;
        }
    }
});

// Cierre con Escape
document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
        cerrarPaneles();

        if (ultimoBotonAbrir) {
            ultimoBotonAbrir.blur();
            ultimoBotonAbrir = null;
        }
    }
});
