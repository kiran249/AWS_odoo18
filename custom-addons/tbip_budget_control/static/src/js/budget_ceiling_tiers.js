/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();

        const resModel = this.props?.list?.resModel;

        if (
            resModel !== "budget.ceiling.tier1.line" &&
            resModel !== "budget.ceiling.tier2.line" &&
            resModel !== "budget.ceiling.tier1.detail" &&
            resModel !== "budget.ceiling.tier1.detail.account"
        ) {
            return;
        }

        const updateHeaders = () => {
            const records = this.props.list.records;
            if (!records || records.length === 0) return;

            const first = records[0];

            const labelMap = {
                planned_amount: first.data?.label_planned_amount,
                planned_central_amount: first.data?.label_central_amount,
                planned_local_amount: first.data?.label_local_amount,
                projected_amount_fy1: first.data?.label_projected_amount_fy1,
                projected_central_amount_fy1: first.data?.label_projected_central_amount_fy1,
                projected_local_amount_fy1: first.data?.label_projected_local_amount_fy1,
                projected_amount_fy2: first.data?.label_projected_amount_fy2,
                projected_central_amount_fy2: first.data?.label_projected_central_amount_fy2,
                projected_local_amount_fy2: first.data?.label_projected_local_amount_fy2,
                proposed_amount: first.data?.label_proposed_amount,
                proposed_amount_fy1: first.data?.label_proposed_amount_fy1,
                proposed_amount_fy2: first.data?.label_proposed_amount_fy2,
                prev_year_commit_total: first.data?.label_prev_year_commit_total,
                prev_year_encum_total: first.data?.label_prev_year_encum_total,
                prev_year_commit: first.data?.label_prev_year_commit,
                prev_year_encum: first.data?.label_prev_year_encum,
                previous_planned: first.data?.label_previous_planned,
                previous_actual: first.data?.label_previous_actual,
                planned: first.data?.label_planned,
                actual: first.data?.label_actual,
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
    }
});