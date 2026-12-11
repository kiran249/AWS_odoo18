/** @odoo-module **/
// Copyright (C) Techno Brain Group
//
// Fixed Asset PDF: send the currently selected monetary display format and
// scaling mode to the report (same keys as the Revenue Shortfall PDF):
//   monetary_format  -> default / k / m / b
//   monetary_scaling -> fixed / threshold
// The monetary_formatter service (tbip_monetary_formatter) is optional; when
// it is not installed the PDF falls back to the default format.

import { registry } from "@web/core/registry";

const REPORT_PREFIX = "tbip_asset_registry_pdf_report.";
const VALID_FORMATS = ["default", "k", "m", "b"];
const VALID_SCALINGS = ["fixed", "threshold"];

let lastBroadcastFormat = null;
let lastBroadcastScaling = null;

window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    const sc = ev.detail?.scaling;
    if (VALID_FORMATS.includes(fmt)) {
        lastBroadcastFormat = fmt;
    }
    if (VALID_SCALINGS.includes(sc)) {
        lastBroadcastScaling = sc;
    }
});

function readService(env, getter, valid, fallback) {
    try {
        const svc = env?.services?.["monetary_formatter"];
        if (svc && typeof svc[getter] === "function") {
            const value = svc[getter]();
            if (valid.includes(value)) {
                return value;
            }
        }
    } catch {}
    return fallback;
}

registry
    .category("ir.actions.report handlers")
    .add("tbip_asset_registry_pdf_report_format_handler", async (action, options, env) => {
        if (
            action.report_type === "qweb-pdf" &&
            (action.report_name || "").startsWith(REPORT_PREFIX)
        ) {
            action.context = {
                ...(action.context || {}),
                monetary_format: readService(env, "getFormat", VALID_FORMATS, lastBroadcastFormat || "default"),
                monetary_scaling: readService(env, "getScaling", VALID_SCALINGS, lastBroadcastScaling || "fixed"),
            };
        }
        // false: let the default qweb-pdf handler download the report.
        return false;
    });
