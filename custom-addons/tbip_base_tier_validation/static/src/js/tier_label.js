

/*import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { onMounted } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";

const TIER_MODELS = [
    'account.move', 'account.payment', 'res.partner', 'res.users',
    'purchase.order', 'budget.budget', 'cash.plan', 'sale.order',
    'hr.employee', 'po.requisition', 'procurement.plan', 'purchase.requisition'
];

patch(FormController.prototype, {

    setup() {
        super.setup(...arguments);
        onMounted(async () => {
            if (this.__owl__?.isDestroyed) return;
            if (!TIER_MODELS.includes(this.model.root?.resModel)) return;
            await this._fetchAndApplyTierLabels();
        });
    },

    async afterExecuteActionButton(clickParams) {
        const result = await super.afterExecuteActionButton(clickParams);
        if (this.__owl__?.isDestroyed) return result;
        if (!TIER_MODELS.includes(this.model.root?.resModel)) return result;
        if (this.__owl__?.isDestroyed) return result;

        await this._fetchAndApplyTierLabels();
        return result;
    },

    async _fetchAndApplyTierLabels() {
        if (this.__owl__?.isDestroyed) return;

        const record = this.model.root;
        if (!record?.resId) return;

        try {
            const labels = await rpc('/tier/get_labels', {
                model: record.resModel,
                res_id: record.resId,
            });

            
            await this._applyLabelsWithRetry(labels);
        } catch (e) {
            console.warn("Failed to fetch tier labels", e);
        }
    },

    _applyLabelsWithRetry(labels, retries = 10, interval = 200) {
        return new Promise((resolve) => {
            let attempts = 0;

            const apply = () => {
                if (this.__owl__?.isDestroyed) return resolve();

                const validateBtn = document.querySelector(".js_tier_validate");
                const rejectBtn = document.querySelector(".js_tier_reject");
                const forwardBtn = document.querySelector(".js_tier_forward");
                const returnBtn = document.querySelector(".js_tier_return");

                const anyExists = validateBtn || rejectBtn || forwardBtn || returnBtn;

                if (anyExists) {
                    if (validateBtn && labels.validate) validateBtn.innerText = labels.validate;
                    if (rejectBtn && labels.reject) rejectBtn.innerText = labels.reject;
                    if (forwardBtn && labels.forward) forwardBtn.innerText = labels.forward;
                    if (returnBtn && labels.return) returnBtn.innerText = labels.return;
                    return resolve();
                }

                attempts++;
                if (attempts < retries) {
                    setTimeout(apply, interval);
                } else {
                    
                    resolve();
                }
            };

            apply();
        });
    }
});*/





import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { onMounted } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";

const TIER_MODELS = [
    'account.move', 'account.payment', 'res.partner', 'res.users',
    'purchase.order', 'budget.budget', 'cash.plan', 'sale.order',
    'hr.employee', 'po.requisition', 'procurement.plan', 'purchase.requisition','budget.planning','budget.preparation'
];

const TIER_SELECTORS = ['.js_tier_validate', '.js_tier_reject', '.js_tier_forward', '.js_tier_return', '.js_tier_hold'];

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this._tierLabels = null;
        this._tierObserver = null;

        onMounted(async () => {
            if (this.__owl__?.isDestroyed) return;
            if (!TIER_MODELS.includes(this.model.root?.resModel)) return;
            await this._fetchAndApplyTierLabels();
        });
    },

    async afterExecuteActionButton(clickParams) {
        const result = await super.afterExecuteActionButton(clickParams);
        if (this.__owl__?.isDestroyed) return result;
        if (!TIER_MODELS.includes(this.model.root?.resModel)) return result;
        await this._fetchAndApplyTierLabels();
        return result;
    },

    async _fetchAndApplyTierLabels() {
        if (this.__owl__?.isDestroyed) return;
        const record = this.model.root;
        if (!record?.resId) return;

        try {
            const labels = await rpc('/tier/get_labels', {
                model: record.resModel,
                res_id: record.resId,
            });
            this._tierLabels = labels;
            this._disconnectObserver();
            this._applyLabelsNow(labels);      // Try immediately first
            this._observeAndApply(labels);     // Then watch for late DOM changes
        } catch (e) {
            console.warn("Failed to fetch tier labels", e);
        }
    },

    _applyLabelsNow(labels) {
        if (this.__owl__?.isDestroyed) return false;
        const map = {
            '.js_tier_validate': labels.validate,
            '.js_tier_reject':   labels.reject,
            '.js_tier_forward':  labels.forward,
            '.js_tier_return':   labels.return,
            '.js_tier_hold':   labels.hold,
        };
        let applied = false;
        for (const [sel, text] of Object.entries(map)) {
            const btn = document.querySelector(sel);
            if (btn && text) {
                btn.innerText = text;
                applied = true;
            }
        }
        return applied;
    },

    _observeAndApply(labels) {
        if (this.__owl__?.isDestroyed) return;

        // Check if buttons are already in DOM — no need for observer
        const alreadyPresent = TIER_SELECTORS.some(s => document.querySelector(s));
        if (alreadyPresent) {
            this._applyLabelsNow(labels);
            return;
        }

        this._tierObserver = new MutationObserver(() => {
            const anyExists = TIER_SELECTORS.some(s => document.querySelector(s));
            if (anyExists) {
                this._applyLabelsNow(labels);
                this._disconnectObserver(); // Stop watching once applied
            }
        });

        this._tierObserver.observe(document.body, {
            childList: true,
            subtree: true,
        });

        // Safety: disconnect after 5s to avoid memory leaks
        setTimeout(() => this._disconnectObserver(), 5000);
    },

    _disconnectObserver() {
        if (this._tierObserver) {
            this._tierObserver.disconnect();
            this._tierObserver = null;
        }
    },
});