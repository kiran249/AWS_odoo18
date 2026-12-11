/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormRenderer } from "@web/views/form/form_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(FormRenderer.prototype, {
    setup() {
        super.setup();

        if (this.props?.record?.resModel !== "budget.preparation") {
            return;
        }

        const updatePageLabel = () => {
            const ceilingTypeId = this.props.record.data?.budget_ceiling_type_id;
            if (!ceilingTypeId) return;

            const displayName = ceilingTypeId[1] || "";
            const newLabel = displayName.toLowerCase().includes("capital")
                ? "Capital Expenditure"
                : "Recurrent Budget";

            const tabs = document.querySelectorAll(
                ".o_form_view .o_notebook .nav-item .nav-link"
            );
            for (const tab of tabs) {
                if (tab.textContent.trim() === "Budget Preparation L1") {
                    tab.textContent = newLabel;
                    break;
                }
            }
        };

        onMounted(() => updatePageLabel());
        onPatched(() => updatePageLabel());
    },
});