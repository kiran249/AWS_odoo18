/** @odoo-module */

import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/**
 * Client action "cheque.configure.popup".
 * All fields are shown at their saved positions, in the printed font and size.
 * The top-left corner of each box is exactly where the text prints.
 * "Save & Close" saves every field and reloads the page (refreshes the preview).
 */
registry.category("actions").add("cheque.configure.popup", async (env, action) => {
    const response = await fetch(`/cheque/configure_attributes?cheque_id=${action.params.cheque_id}`);
    if (!response.ok) {
        env.services.notification.add("Cheque design not found.", { type: "danger" });
        return;
    }
    document.querySelector("#cheque-configure-modal")?.parentElement?.remove();
    const wrapper = document.createElement("div");
    wrapper.innerHTML = await response.text();
    document.body.appendChild(wrapper);
    setupChequeConfiguration(wrapper, env);
});

function setupChequeConfiguration(wrapper, env) {
    const modal = wrapper.querySelector("#cheque-configure-modal");
    const container = modal.querySelector(".cheque-background-container");
    const status = modal.querySelector("#cheque-configure-status");
    const fontSize = parseFloat(container.dataset.fontSize) || 14;
    const fields = [...container.querySelectorAll(".o_cheque_field")];

    for (const el of fields) {
        Object.assign(el.style, {
            left: `${parseInt(el.dataset.x) || 0}px`,
            top: `${parseInt(el.dataset.y) || 0}px`,
            fontSize: `${fontSize}px`,
            fontWeight: el.dataset.bold === "0" ? "normal" : "bold",
            // outline does not move the text, so the box corner = printed text corner
            outline: "2px dashed #28a745",
            backgroundColor: "rgba(255, 255, 255, 0.6)",
            cursor: "move",
            userSelect: "none",
            zIndex: 20,
        });
        el.addEventListener("mouseenter", () => (status.textContent = el.title));
        makeDraggable(el, container, status);
    }

    const close = () => wrapper.remove();
    modal.querySelector("#cheque-configure-close").addEventListener("click", close);
    modal.querySelector("#cheque-configure-cancel").addEventListener("click", close);
    modal.querySelector("#save-and-close").addEventListener("click", async () => {
        const positions = fields.map((el) => ({
            id: parseInt(el.dataset.id),
            x1: Math.round(el.offsetLeft),
            y1: Math.round(el.offsetTop),
            x2: Math.round(el.offsetLeft + el.offsetWidth),
            y2: Math.round(el.offsetTop + el.offsetHeight),
        }));
        const result = await rpc("/cheque/save_positions", { positions });
        if (result.status === "success") {
            close();
            window.location.reload();
        } else {
            env.services.notification.add("Could not save the positions.", { type: "danger" });
        }
    });
}

function makeDraggable(el, parent, status) {
    let offsetX = 0;
    let offsetY = 0;
    let dragging = false;
    el.addEventListener("mousedown", (e) => {
        const rect = el.getBoundingClientRect();
        offsetX = e.clientX - rect.left;
        offsetY = e.clientY - rect.top;
        dragging = true;
        el.style.zIndex = 100;
        e.preventDefault();
    });
    document.addEventListener("mousemove", (e) => {
        if (!dragging) {
            return;
        }
        const rect = parent.getBoundingClientRect();
        const left = Math.max(0, Math.min(e.clientX - rect.left - offsetX, rect.width - el.offsetWidth));
        const top = Math.max(0, Math.min(e.clientY - rect.top - offsetY, rect.height - el.offsetHeight));
        el.style.left = `${Math.round(left)}px`;
        el.style.top = `${Math.round(top)}px`;
        status.textContent = `${el.title}: X ${Math.round(left)}, Y ${Math.round(top)}`;
    });
    document.addEventListener("mouseup", () => {
        if (dragging) {
            dragging = false;
            el.style.zIndex = 20;
        }
    });
}
