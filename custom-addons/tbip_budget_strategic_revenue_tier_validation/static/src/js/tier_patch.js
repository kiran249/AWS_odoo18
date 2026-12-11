/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { onMounted } from "@odoo/owl";

const CUSTOM_MODELS = ['strategic.revenue.targets'];

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);  // calls base patch's setup

        onMounted(async () => {
            if (this.__owl__?.isDestroyed) return;
            if (!CUSTOM_MODELS.includes(this.model.root?.resModel)) return;
            await this._fetchAndApplyTierLabels();  // reuse base method
        });
    },

    async afterExecuteActionButton(clickParams) {
        const result = await super.afterExecuteActionButton(clickParams);
        if (this.__owl__?.isDestroyed) return result;
        if (!CUSTOM_MODELS.includes(this.model.root?.resModel)) return result;
        await this._fetchAndApplyTierLabels();  // reuse base method
        return result;
    },
});
