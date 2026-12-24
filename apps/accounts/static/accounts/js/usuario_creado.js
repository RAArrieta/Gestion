
document.addEventListener("DOMContentLoaded", () => {

    const botonCopiar = document.getElementById("copiar-contrasena");
    const campoContrasena = document.getElementById("contrasena-temporal");

    if (!botonCopiar || !campoContrasena) {
        return;
    }

    botonCopiar.addEventListener("click", async () => {

        const contrasena = campoContrasena.textContent.trim();

        try {

            await navigator.clipboard.writeText(contrasena);

            botonCopiar.innerHTML = '<i class="bi bi-check-lg"></i>';
            botonCopiar.classList.add("copiado");

            botonCopiar.setAttribute("aria-label", "Contraseña copiada");

        } catch (error) {

            alert("No se pudo copiar la contraseña. Seleccionala y copiala manualmente.");

        }

    });

});
