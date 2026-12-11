/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { onMounted } from "@odoo/owl";

const CUSTOM_MODELS = ["stock.adjustment.request"];

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);

        onMounted(async () => {
            if (this.__owl__?.isDestroyed) return;
            if (!CUSTOM_MODELS.includes(this.model.root?.resModel)) return;
            await this._fetchAndApplyTierLabels();
        });
    },

    async afterExecuteActionButton(clickParams) {
        const result = await super.afterExecuteActionButton(clickParams);
        if (this.__owl__?.isDestroyed) return result;
        if (!CUSTOM_MODELS.includes(this.model.root?.resModel)) return result;
        await this._fetchAndApplyTierLabels();
        return result;
    },
});
