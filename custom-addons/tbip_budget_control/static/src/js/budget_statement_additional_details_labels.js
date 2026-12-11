/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();

        const resModel = this.props?.list?.resModel;
        if (resModel !== "budget.statement.additional.details") {
            return;
        }

        const updateHeaders = () => {
            const records = this.props.list.records;
            if (!records || records.length === 0) return;

            const first = records[0];

            const labelMap = {
                current_year_approved:       first.data?.label_current_year_approved,
                plus_1_approved:             first.data?.label_plus_1_approved,
                plus_2_approved:             first.data?.label_plus_2_approved,
                current_year_approved_final: first.data?.label_current_year_approved_final,
                plus_1_approved_final:       first.data?.label_plus_1_approved_final,
                plus_2_approved_final:       first.data?.label_plus_2_approved_final,
            };

            const headers = document.querySelectorAll(
                ".o_list_renderer thead th[data-name]"
            );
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
    }
});