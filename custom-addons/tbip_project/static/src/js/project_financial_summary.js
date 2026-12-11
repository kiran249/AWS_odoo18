/** @odoo-module **/

import { registry } from "@web/core/registry";
import { formatMonetary } from "@web/views/fields/formatters";
import { Component } from "@odoo/owl";

/**
 * Financial summary strip for the project's Financial Details tab.
 *
 * Self-contained on purpose: it renders with plain SVG and CSS and pulls every
 * figure from fields already stored on project.project, so it depends on no
 * other tbip module and on no charting library.
 */
export class ProjectFinancialSummary extends Component {
    static template = "tbip_project.ProjectFinancialSummary";
    static props = { "*": true };

    get data() {
        const d = this.props.record.data;
        const estimate = d.cost_estimate_total || 0;
        const final = d.final_project_cost || 0;
        const billed = d.billed_amount || 0;
        const paid = d.payments_made || 0;

        // Derived here rather than read from payments_pending, so the bar's
        // three segments always add up to the base even if that stored field
        // is stale or its meaning changes.
        const pending = Math.max(billed - paid, 0);

        // The bar must never overflow, so it is scaled to the largest figure
        // in play rather than assuming the estimate is the biggest.
        const base = Math.max(estimate, final, billed, 0);
        const unbilled = Math.max(base - billed, 0);
        const pct = (v) => (base > 0 ? (v / base) * 100 : 0);

        return {
            estimate, final, billed, paid, pending, base, unbilled,
            paidPct: pct(paid),
            pendingPct: pct(pending),
            unbilledPct: pct(unbilled),
            // Ring ratios: billed against the cost base, paid and pending
            // against what has actually been billed.
            // All three rings share the cost base, so they are comparable
            // with each other and with the bar beneath. Measuring paid and
            // pending against billed instead made Pending read 100% next to
            // a bar that was only two thirds filled.
            billedRing: base > 0 ? Math.min(billed / base, 1) : 0,
            paidRing: base > 0 ? Math.min(paid / base, 1) : 0,
            pendingRing: base > 0 ? Math.min(pending / base, 1) : 0,
            // A post-tender award above the approved estimate is the one thing
            // here a reviewer needs flagged.
            overEstimate: estimate > 0 && final > estimate,
            variance: final - estimate,
        };
    }

    /** Dash array for a ring of radius 16 at the given ratio. */
    ringDash(ratio) {
        const circumference = 2 * Math.PI * 16;
        return `${(ratio * circumference).toFixed(2)} ${circumference.toFixed(2)}`;
    }

    money(value) {
        return formatMonetary(value, {
            currencyId: this.props.record.data.currency_id?.[0],
        });
    }

    percent(ratio) {
        return `${Math.round(ratio * 100)}%`;
    }
}

export const projectFinancialSummary = {
    component: ProjectFinancialSummary,
    fieldDependencies: [
        { name: "cost_estimate_total", type: "monetary" },
        { name: "final_project_cost", type: "monetary" },
        { name: "billed_amount", type: "monetary" },
        { name: "payments_made", type: "monetary" },
        { name: "currency_id", type: "many2one" },
    ],
};

registry.category("view_widgets").add(
    "project_financial_summary", projectFinancialSummary);
