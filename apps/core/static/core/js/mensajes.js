
document.addEventListener("DOMContentLoaded", () => {

    const mensajes = document.querySelectorAll(".mensaje");

    mensajes.forEach((mensaje) => {

        // Esperamos 5 segundos antes de ocultarlo.
        setTimeout(() => {

            mensaje.classList.add("mensaje-saliendo");

            // Eliminamos el mensaje cuando termina la animación.
            mensaje.addEventListener("animationend", () => {
                mensaje.remove();
            }, { once: true });

        }, 5000);

    });

});
