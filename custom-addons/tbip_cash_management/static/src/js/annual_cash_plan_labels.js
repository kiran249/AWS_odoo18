/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();

        const resModel = this.props?.list?.resModel;

        if (
            resModel !== "annual.cash.plan.line" &&
            resModel !== "consolidated.cash.plan.line" &&
            resModel !== "national.consolidated.cash.plan.line" &&
            resModel !== "monthly.cash.plan.line" &&
            resModel !== "monthly.consolidated.cash.plan.line" &&
            resModel !== "other.commitment.line" &&
            resModel !== "annual.cash.plan.summary" &&
            resModel !== "salary.allowance.cash.plan.line"
        ) {
            return;
        }

        const updateHeaders = () => {
            const records = this.props.list.records;
            if (!records || records.length === 0) return;

            const first = records[0];

            const labelMap = {
                month_01: first.data?.month_label_01,
                month_02: first.data?.month_label_02,
                month_03: first.data?.month_label_03,
                month_04: first.data?.month_label_04,
                month_05: first.data?.month_label_05,
                month_06: first.data?.month_label_06,
                month_07: first.data?.month_label_07,
                month_08: first.data?.month_label_08,
                month_09: first.data?.month_label_09,
                month_10: first.data?.month_label_10,
                month_11: first.data?.month_label_11,
                month_12: first.data?.month_label_12,
                prev_month_01: first.data?.month_label_01 ? first.data.month_label_01 + ' (Prev Plan)' : undefined,
                prev_actual_month_01: first.data?.month_label_01 ? first.data.month_label_01 + ' (Prev Actual)' : undefined,
                prev_month_02: first.data?.month_label_02 ? first.data.month_label_02 + ' (Prev Plan)' : undefined,
                prev_actual_month_02: first.data?.month_label_02 ? first.data.month_label_02 + ' (Prev Actual)' : undefined,
                prev_month_03: first.data?.month_label_03 ? first.data.month_label_03 + ' (Prev Plan)' : undefined,
                prev_actual_month_03: first.data?.month_label_03 ? first.data.month_label_03 + ' (Prev Actual)' : undefined,
                prev_month_04: first.data?.month_label_04 ? first.data.month_label_04 + ' (Prev Plan)' : undefined,
                prev_actual_month_04: first.data?.month_label_04 ? first.data.month_label_04 + ' (Prev Actual)' : undefined,
                prev_month_05: first.data?.month_label_05 ? first.data.month_label_05 + ' (Prev Plan)' : undefined,
                prev_actual_month_05: first.data?.month_label_05 ? first.data.month_label_05 + ' (Prev Actual)' : undefined,
                prev_month_06: first.data?.month_label_06 ? first.data.month_label_06 + ' (Prev Plan)' : undefined,
                prev_actual_month_06: first.data?.month_label_06 ? first.data.month_label_06 + ' (Prev Actual)' : undefined,
                prev_month_07: first.data?.month_label_07 ? first.data.month_label_07 + ' (Prev Plan)' : undefined,
                prev_actual_month_07: first.data?.month_label_07 ? first.data.month_label_07 + ' (Prev Actual)' : undefined,
                prev_month_08: first.data?.month_label_08 ? first.data.month_label_08 + ' (Prev Plan)' : undefined,
                prev_actual_month_08: first.data?.month_label_08 ? first.data.month_label_08 + ' (Prev Actual)' : undefined,
                prev_month_09: first.data?.month_label_09 ? first.data.month_label_09 + ' (Prev Plan)' : undefined,
                prev_actual_month_09: first.data?.month_label_09 ? first.data.month_label_09 + ' (Prev Actual)' : undefined,
                prev_month_10: first.data?.month_label_10 ? first.data.month_label_10 + ' (Prev Plan)' : undefined,
                prev_actual_month_10: first.data?.month_label_10 ? first.data.month_label_10 + ' (Prev Actual)' : undefined,
                prev_month_11: first.data?.month_label_11 ? first.data.month_label_11 + ' (Prev Plan)' : undefined,
                prev_actual_month_11: first.data?.month_label_11 ? first.data.month_label_11 + ' (Prev Actual)' : undefined,
                prev_month_12: first.data?.month_label_12 ? first.data.month_label_12 + ' (Prev Plan)' : undefined,
                prev_actual_month_12: first.data?.month_label_12 ? first.data.month_label_12 + ' (Prev Actual)' : undefined,

                planned_amount: first.data?.month_display,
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