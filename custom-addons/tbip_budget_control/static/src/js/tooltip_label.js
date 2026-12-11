/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component } from "@odoo/owl";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class TooltipLabel extends Component {
    static props = standardFieldProps;

    // ---------------- VALUE ----------------
    get value() {
        return this.props.record?.data?.[this.props.name] || "";
    }

    // ---------------- YEAR RESOLUTION ----------------
    get yearLabel() {
        const record = this.props.record?.data;

        // Try fiscal year
        const fy = record?.fiscal_year_id;
        if (fy && fy[1]) {
            const match = fy[1].match(/\d{4}/);
            if (match) return parseInt(match[0]);
        }

        return null;
    }

    // ---------------- YEAR WITH OFFSET ----------------
    get computedYear() {
        const baseYear = this.yearLabel;
        if (!baseYear) return "FY";

        const name = this.props.name || "";

        if (name.includes("fy2") || name.includes("_2")) {
            return baseYear + 2;
        }
        if (name.includes("fy1") || name.includes("_1")) {
            return baseYear + 1;
        }

        return baseYear;
    }

    // ---------------- HELP ----------------
    get help() {
        const field = this.props.record?.fields?.[this.props.name];
        let base = field?.help;

        if (!base) return "";

        const year = this.computedYear;

        return this._formatFormula(base, year);
    }

    // ---------------- TOKEN ENGINE ----------------
    _formatFormula(formula, year) {
        if (!year) return formula;

        // Replace {Term} → Term (Year)
        let result = formula.replace(/\{([^}]+)\}/g, (_, term) => {
            return `${term} (${year})`;
        });

        // Clean accidental double spaces
        result = result.replace(/\s+/g, " ").trim();

        return result;
    }
}

// ---------------- TEMPLATE ----------------
TooltipLabel.template = "tbip_budget_control.TooltipLabel";

// ---------------- REGISTER ----------------
registry.category("fields").add("tooltip_label", {
    component: TooltipLabel,
});