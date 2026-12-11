/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormRenderer } from "@web/views/form/form_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(FormRenderer.prototype, {
    setup() {
        super.setup();

        const resModel = this.props?.record?.resModel;

        if (
            resModel !== "budget.preparation.l1" &&
            resModel !== "budget.preparation.l2"
            
        ) {
            return;
        }

        const updateFormLabels = () => {
            const record = this.props.record;
            if (!record || !record.data) return;

            const data = record.data;

            const labelMap = {
                total_deviation_amount: data.label_total_deviation_amount,
                total_deviation_amount_f1: data.label_total_deviation_amount_f1,
                total_deviation_amount_f2: data.label_total_deviation_amount_f2,

                
            };

            const labels = document.querySelectorAll(
                ".o_form_renderer label.o_form_label"
            );

            labels.forEach((label) => {
                const forAttr = label.getAttribute("for");

                if (!forAttr) return;

                Object.keys(labelMap).forEach((fieldName) => {
                    if (
                        forAttr.includes(fieldName) &&
                        labelMap[fieldName]
                    ) {
                        label.textContent = labelMap[fieldName];
                    }
                });
            });
        };

        onMounted(() => updateFormLabels());
        onPatched(() => updateFormLabels());
    },
});