/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();

        const resModel = this.props?.list?.resModel;

        // Apply only to Budget Supplementary Finance Line
        if (resModel !== "budget.supplimentary.finance.line") {
            return;
        }

        const updateHeaders = () => {
            const records = this.props.list.records;
            if (!records || !records.length) {
                return;
            }

            const firstRecord = records[0];

            const labelMap = {
                amt_current: firstRecord.data?.label_current,
            };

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