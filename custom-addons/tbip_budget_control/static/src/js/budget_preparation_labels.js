/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();

        const resModel = this.props?.list?.resModel;

		if (
		    resModel !== "budget.preparation.l1" &&
		    resModel !== "budget.preparation.l2" &&
		    resModel !== "budget.ceiling.line" &&
			resModel !== "budget.strategic.ceiling.line" &&
            resModel !== "budget.strategic.ceiling.line.revenue" &&
            resModel !== "budget.strategic.sector.line" &&
            resModel !== "budget.strategic.ceiling.line.expenditure" &&
			resModel !== "additional.details" &&
			resModel !== "budget.statement.revenue.detail" &&
			resModel !== "budget.statement.expenditure.detail" &&
			resModel !== "budget.ceiling.tier1.detail" &&
            resModel !== "budget.preparation.l1.sector.line"
			
			
		) {
		    return;
		}

        const updateHeaders = () => {
            const records = this.props.list.records;
            if (!records || records.length === 0) return;

            const first = records[0];

            const labelMap = {
                fy_planned_amount: first.data?.label_fy_planned_amount,
				planned_amount: first.data?.label_planned_amount,
                fy_tier1_central: first.data?.fy_tier1_central_label,
                fy_tier1_local: first.data?.fy_tier1_local_label,
                fy_1_tier1_central: first.data?.fy_1_tier1_central_label,
                fy_1_tier1_local: first.data?.fy_1_tier1_local_label,
                fy_2_tier1_central: first.data?.fy_2_tier1_central_label,
                fy_2_tier1_local: first.data?.fy_2_tier1_local_label,
                fy_minus_2_planned_amount: first.data?.label_fy_minus_2_planned_amount,
                fy_minus_1_planned_amount: first.data?.label_fy_minus_1_planned_amount,
                
                variance_fy: first.data?.label_variance_fy,
                variance_fy1: first.data?.label_variance_fy1,
                variance_fy2: first.data?.label_variance_fy2,
                fy_requested_amount: first.data?.label_fy_requested_amount,
                plus_1_projected_amount: first.data?.label_plus_1_projected_amount,
                plus_1_requested_amount: first.data?.label_plus_1_requested_amount,
                plus_2_projected_amount: first.data?.label_plus_2_projected_amount,
                plus_2_requested_amount: first.data?.label_plus_2_requested_amount,
                fy_percentage: first.data?.fy_percentage_label,
                fy_plus_1_percentage: first.data?.fy_plus_1_percentage_label,
                fy_plus_2_percentage: first.data?.fy_plus_2_percentage_label,
                proposed_ceiling_amount: first.data?.label_proposed_ceiling_amount,
                proposed_ceiling_amount_fy1: first.data?.label_proposed_ceiling_amount_fy1,
                proposed_ceiling_amount_fy2: first.data?.label_proposed_ceiling_amount_fy2,
                y_minus_2_approved: first.data?.label_y_minus_2_approved,
                y_minus_2_actual: first.data?.label_y_minus_2_actual,
                y_minus_1_approved: first.data?.label_y_minus_1_approved,
				
				current_year_approved: first.data?.label_current_year_approved,
				plus_1_approved: first.data?.label_plus_1_approved,
				plus_2_approved: first.data?.label_plus_2_approved,
				
				current_year_approved_final: first.data?.label_current_year_approved_final,
				plus_1_approved_final: first.data?.label_plus_1_approved_final,
				plus_2_approved_final: first.data?.label_plus_2_approved_final,
				
				balance: first.data?.label_balance,
				balance_fy1: first.data?.label_balance_fy1,
				balance_fy2: first.data?.label_balance_fy2,
				
				off_budget_amount: first.data?.label_off_budget_amount,
				off_budget_amount_fy1: first.data?.label_off_budget_amount_fy1,
				off_budget_amount_fy2: first.data?.label_off_budget_amount_fy2,
				
				current_amount: first.data?.label_current_amount,
				plus_1_amount: first.data?.label_plus_1_amount,
				plus_2_amount: first.data?.label_plus_2_amount,
				
				planned_amount_current: first.data?.label_planned_amount_current,
				projected_amount_fy1: first.data?.label_projected_amount_fy1,
				projected_amount_fy2: first.data?.label_projected_amount_fy2,
                allocated_amount: first.data?.allocated_label,
                allocated_amount_plus_1: first.data?.allocated_label_plus_1,
                allocated_amount_plus_2: first.data?.allocated_label_plus_2,
                commitment_amount: first.data?.label_commitment_amount,
                obligation_amount: first.data?.label_obligation_amount,
                procurement_amount: first.data?.label_procurement_amount,
                prev_commitment_amount: first.data?.label_prev_commitment_amount,
                prev_obligation_amount: first.data?.label_prev_obligation_amount,
                prev_procurement_amount: first.data?.label_prev_procurement_amount,
			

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