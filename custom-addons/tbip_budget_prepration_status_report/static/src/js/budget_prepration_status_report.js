/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const REPORT_MODEL = "tbip.budget.prepration.status.report";

export class BudgetPreprationStatusReport extends Component {
    static template = "tbip_budget_prepration_status_report.Report";
    static components = { Layout };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.ui = useService("ui");

        const ctx = this.props.action.context || {};
        this.options = ctx.report_options || {};
        this.display = { controlPanel: {}, searchPanel: false };

        this.state = useState({
            loaded: false,
            busy: false,
            context: {},
            groups: [],
            statuses: [],
            count: 0,
            empty: false,
            error: false,
        });
        onWillStart(() => this.loadReport());
    }

    async loadReport() {
        try {
            const data = await this.orm.call(REPORT_MODEL, "get_report_data", [this.options]);
            this.state.context = data.context;
            this.state.empty = data.empty;
            this.state.count = data.count;
            this.state.statuses = data.statuses;
            // Organisation groups start unfolded
            this.state.groups = data.groups.map((g) => ({ ...g, isFolded: false }));
        } catch (e) {
            this.state.error = e.data?.message || e.message || _t("The report could not be loaded.");
        }
        this.state.loaded = true;
    }

    /** Badge colour of a workflow state (keyword based, any workflow). */
    statusBadgeClass(key) {
        const k = (key || "").toLowerCase();
        if (/(approv|done|confirm|valid|post|final)/.test(k)) {
            return "text-bg-success";
        }
        if (/(reject|cancel|refus|return)/.test(k)) {
            return "text-bg-danger";
        }
        if (/(submit|review|progress|wait|pending|to_approve|verif)/.test(k)) {
            return "text-bg-warning";
        }
        return "text-bg-info"; // draft & others
    }

    toggleGroup(group) {
        group.isFolded = !group.isFolded;
    }

    onCaretKeydown(ev, group) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.toggleGroup(group);
        }
    }

    unfoldAll() {
        for (const g of this.state.groups) {
            g.isFolded = false;
        }
    }

    foldAll() {
        for (const g of this.state.groups) {
            g.isFolded = true;
        }
    }

    /** Open the Budget Preparation form from a row. */
    openPreparation(line) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "budget.preparation",
            res_id: line.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async onClickPrintPdf() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const action = await this.orm.call(REPORT_MODEL, "action_print_pdf", [this.options]);
            await this.actionService.doAction(action);
        } finally {
            this.state.busy = false;
        }
    }

    async onClickPrintXlsx() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        this.ui.block();
        try {
            await download({
                url: "/tbip_budget_prepration_status_report/xlsx",
                data: { options: JSON.stringify(this.options) },
            });
        } finally {
            this.ui.unblock();
            this.state.busy = false;
        }
    }
}

registry.category("actions").add("tbip_budget_prepration_status_report", BudgetPreprationStatusReport);
