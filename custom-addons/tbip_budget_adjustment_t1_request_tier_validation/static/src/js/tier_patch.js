// tbip_budget_adjustment_t1_tier_validation/static/src/js/tier_patch.js

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { onMounted } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";

const CUSTOM_MODELS = ['budget.adjustment.t1.request'];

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
        const result = await super.afterExecuteActionButton(clickParams); // base handles its models
        if (this.__owl__?.isDestroyed) return result;
        if (!CUSTOM_MODELS.includes(this.model.root?.resModel)) return result;
        await this._fetchAndApplyTierLabels();  // reuse base method
        return result;
    },
});
