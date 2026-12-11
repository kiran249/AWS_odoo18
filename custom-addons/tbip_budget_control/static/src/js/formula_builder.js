/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";

export class FormulaBuilder extends Component {
    setup() {}

    onClickToken(ev) {
        const value = ev.target.dataset.value;
        if (value) {
            this.props.record.update({
                formula: (this.props.record.data.formula || "") + " " + value,
            });
        }
    }

    onClear() {
        this.props.record.update({
            formula: "",
        });
    }
}

// Attach Template HERE
FormulaBuilder.template = "tbip_budget_control.FormulaBuilder";

// Register Component HERE
registry.category("fields").add("formula_builder", {
    component: FormulaBuilder,
});
