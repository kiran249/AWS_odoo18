/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();

        const resModel = this.props?.list?.resModel;

        if (resModel !== "budget.state.budget.statement.summary.line") {
            return;
        }

        const updateHeaders = () => {
            const records = this.props.list.records;
            if (!records || records.length === 0) return;

            const first = records[0];

            const labelMap = {
                fy_minus_2_approved: first.data?.label_fy_minus_2_approved,
                fy_minus_1_approved: first.data?.label_fy_minus_1_approved,
                fy_approved: first.data?.label_fy_approved,
                fy_plus_1_approved: first.data?.label_fy_plus_1_approved,
                fy_plus_2_approved: first.data?.label_fy_plus_2_approved,
            };

            const headers = document.querySelectorAll(".o_list_renderer thead th[data-name]");

            headers.forEach((th) => {
                const fieldName = th.getAttribute("data-name");
                if (fieldName && labelMap[fieldName]) {
                    const span = th.querySelector("span.d-block.min-w-0.text-truncate");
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
