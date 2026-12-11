/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormRenderer } from "@web/views/form/form_renderer";
import { onMounted, onPatched } from "@odoo/owl";

patch(FormRenderer.prototype, {
    setup() {
        super.setup();

        if (this.props?.record?.resModel !== "budget.planning") {
            return;
        }

        const updatePageLabel = () => {
            const record = this.props.record;
            const category = record.data?.budget_category;
            if (!category) return;

            // record.fields.budget_category.selection is delivered by the server
            // as [[value, translated_label], ...] — translation already applied
            // for the current user's language.
            const selection = record.fields?.budget_category?.selection || [];
            const entry = selection.find(([val]) => val === category);
            const newLabel = entry?.[1];
            if (!newLabel) return;

            const tab = document.querySelector(
                ".o_form_view .o_notebook .nav-item:first-child .nav-link"
            );
            if (tab && tab.textContent.trim() !== newLabel) {
                tab.textContent = newLabel;
            }
        };

        onMounted(() => updatePageLabel());
        onPatched(() => updatePageLabel());
    },
});