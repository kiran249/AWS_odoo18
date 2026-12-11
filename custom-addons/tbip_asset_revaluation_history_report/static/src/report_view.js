/** @odoo-module **/
// Asset Revaluation History screen: foldable grouped table with Unfold All / Fold All,
// Print PDF, Print XLSX and Change Filters.

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class RevaluationHistoryReportView extends Component {
    static template = "tbip_asset_revaluation_history_report.ReportView";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.model = "asset.revaluation.history.report";
        this.resId = (this.props.action.params || {}).res_id;
        this.state = useState({ data: null, error: "", loading: true, folded: {} });
        onWillStart(() => this.load());
    }

    async load() {
        if (!this.resId) {
            this.state.error = "The report filters are no longer available. Open the report again from the menu.";
            this.state.loading = false;
            return;
        }
        try {
            this.state.data = await this.orm.call(this.model, "get_view_data", [[this.resId]]);
            this.foldAll();
        } catch (error) {
            this.state.error = "The report filters are no longer available. Open the report again from the menu.";
            throw error;
        } finally {
            this.state.loading = false;
        }
    }

    isFolded(index) {
        return !!this.state.folded[index];
    }

    toggle(index) {
        this.state.folded[index] = !this.state.folded[index];
    }

    foldAll() {
        const folded = {};
        (this.state.data?.groups || []).forEach((group, index) => (folded[index] = true));
        this.state.folded = folded;
    }

    unfoldAll() {
        this.state.folded = {};
    }

    cellClass(column, extra = "") {
        return [column.numeric ? "text-end" : "", extra].filter(Boolean).join(" ");
    }

    async run(method) {
        const action = await this.orm.call(this.model, method, [[this.resId]]);
        if (action) {
            await this.actionService.doAction(action);
        }
    }
}

registry.category("actions").add("tbip_revaluation_history_report_view", RevaluationHistoryReportView);