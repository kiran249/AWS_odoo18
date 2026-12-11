/** @odoo-module **/
// Copyright (C) Techno Brain Group
//
// Keeps the hidden monetary_format field of the Budget Ceiling vs Estimate
// Variance Report wizard in sync with the global (systray) monetary display
// format (tbip_monetary_formatter service):
//   monetary_format  -> default / k / m / b
// Same approach as tbip_budget_circular_pdf_report/circular_print_current_view.js.
// The field travels with the wizard options, so Preview, Print PDF and
// Export Excel all use the selected format.

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { onMounted, onWillUnmount } from "@odoo/owl";

const WIZARD_MODEL = "tbip.budget.ceiling.variance.report.wizard";
const VALID_FORMATS = ["default", "k", "m", "b"];

let lastBroadcastFormat = null;

// Remember the last broadcast format, used if the service is not available.
window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    if (VALID_FORMATS.includes(fmt)) {
        lastBroadcastFormat = fmt;
    }
});

function getCurrentMonetaryFormat(env) {
    try {
        const svc = env?.services?.["monetary_formatter"];
        if (svc && typeof svc.getFormat === "function") {
            const f = svc.getFormat();
            if (VALID_FORMATS.includes(f)) {
                return f;
            }
        }
    } catch {}
    return lastBroadcastFormat || "default";
}

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.props.resModel !== WIZARD_MODEL) {
            return;
        }

        const syncFormat = (fmt) => {
            const root = this.model?.root;
            if (!root || !VALID_FORMATS.includes(fmt)) return;
            if (root.data.monetary_format !== fmt) {
                root.update({ monetary_format: fmt });
            }
        };

        const onFormatChanged = (ev) => syncFormat(ev.detail?.format);

        onMounted(() => {
            syncFormat(getCurrentMonetaryFormat(this.env));
            window.addEventListener("monetary-format-changed", onFormatChanged);
        });
        onWillUnmount(() => {
            window.removeEventListener("monetary-format-changed", onFormatChanged);
        });
    },
});
