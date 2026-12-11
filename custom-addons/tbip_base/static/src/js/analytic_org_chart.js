/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

export class AnalyticOrgChart extends Component {
    static template = "zb_ifmis_accounting.AnalyticOrgChart";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ hierarchy: {} });

        onWillStart(async () => {
            const model = this.props.record?.resModel || "account.analytic.account";
            const id = this.props.record?.resId;
            if (id) {
                await this.loadHierarchy(id, model);
            }
        });
    }

    async loadHierarchy(id, model) {
        try {
            const data = await this.orm.call(
                model,
                "get_child_dept",
                [id, model]
            );
            this.state.hierarchy = {
                parent: data.parent,
                self: { id, name: data.self },
                children: data.child || [],
            };
        } catch (error) {
            console.error("Failed to load analytic hierarchy:", error);
        }
    }

    async openAnalyticAccount(id) {
        if (!id) return;
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.analytic.account",
            res_id: id,
            views: [[false, "form"]],
            target: "current",
            name: _t("Analytic Account"),
        });
    }
}

//Register correctly with registry
registry.category("view_widgets").add("analytic_org_chart", {
    component: AnalyticOrgChart,
});