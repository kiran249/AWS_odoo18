/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { AnalyticDistribution } from "@analytic/components/analytic_distribution/analytic_distribution";

patch(AnalyticDistribution.prototype, {
    recordProps(line) {
        const result = super.recordProps(...arguments);
        for (const account of line.analyticAccounts) {
            const fieldName = this.planIdToColumn[account.planId];
            const field = result.fields[fieldName];
            console.log(field, "FIELD")
            if (!field) {
                continue;
            }
            const plan = this.allPlans.find(
                p => p.id === account.planId
            );
            if (!plan) {
                continue;
            }
            if (
                plan.allowed_account_ids &&
                plan.allowed_account_ids.length
            ) {
                field.domain = [
                    "&",
                    ...field.domain,
                    ["id", "in", plan.allowed_account_ids],
                ];
            }
        }
        return result;
    },

});