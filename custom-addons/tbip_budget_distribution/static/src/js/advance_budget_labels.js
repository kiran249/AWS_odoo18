/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();

        const resModel = this.props?.list?.resModel;
        if (
            resModel !== "advance.budget.line"
        ) {
            return;
        }

        const updateHeaders = () => {
            const records = this.props.list.records;
            if (!records || records.length === 0) return;

            const first = records[0];
            let labelMap = {};
            if (resModel === "advance.budget.line") {
                labelMap = {
                    actual_amount: first.data?.label_actual_amount,
                    planned_amount: first.data?.label_planned_amount,
                    advance_amount: first.data?.label_advance_amount,
                    computed_advance_amount: first.data?.label_computed_advance_amount,
                };
            }

            const headers = document.querySelectorAll(
                ".o_list_renderer thead th[data-name]"
            );
            headers.forEach((th) => {
                const fieldName = th.getAttribute("data-name");
                if (fieldName && labelMap[fieldName]) {
                    const span = th.querySelector(
                        "span.d-block.min-w-0.text-truncate"
                    );
                    if (span) {
                        span.textContent = labelMap[fieldName];
                    }
                }
            });
        };

        onMounted(() => updateHeaders());
        onPatched(() => updateHeaders());
    },
});
