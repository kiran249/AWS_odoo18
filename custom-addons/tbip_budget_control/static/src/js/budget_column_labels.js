/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();

        if (
            this.props?.list?.resModel !== "budget.planning.line" &&
            this.props?.list?.resModel !== "budget.planning.line.detail"
        ) {
            return;
        }

        const updateHeaders = () => {
            const records = this.props.list.records;
            if (!records || records.length === 0) return;

            const first = records[0];

            const labelMap = {
                amt_minus_2: first.data?.label_minus_2,
                amt_minus_1: first.data?.label_minus_1,
                amt_current: first.data?.label_current,
                amt_plus_1:  first.data?.label_plus_1,
                amt_plus_2:  first.data?.label_plus_2,
            };

            // Use data-name attribute (not data-field)
            const headers = document.querySelectorAll(".o_list_renderer thead th[data-name]");

            headers.forEach((th) => {
                const fieldName = th.getAttribute("data-name");
                if (fieldName && labelMap[fieldName]) {
                    // Target the specific span that holds the label text
                    const span = th.querySelector("span.d-block.min-w-0.text-truncate");
                    if (span) {
                        span.textContent = labelMap[fieldName];
                    }
                }
            });
        };

        onMounted(() => updateHeaders());
        onPatched(() => updateHeaders());
    }
});