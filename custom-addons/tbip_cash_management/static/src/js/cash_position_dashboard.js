/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { router } from "@web/core/browser/router";

export class CashPositionDashboard extends Component {
    static template = "tbip_cash_management.CashPositionDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");

        this.state = useState({
            loading: true,
            error: null,
            grouped: false,
            groups: [],
            rows: [],
            grandTotal: 0,
            currencyName: "",
            asOfDate: "",
            collapsedGroups: {},
            journalId: false,
            segment1Id: false,
            segment2Id: false,
        });

        onWillStart(() => this.loadData());
    }

    /** Resolve the current filter ids: prefer the URL (survives a hard
     * refresh since it's read straight from the address bar), and fall
     * back to the action's params (only present on the very first
     * navigation in from the filter wizard, before anything is in the URL
     * yet). Whichever wins, we immediately mirror it into the URL so a
     * refresh from this point on keeps working.
     */
    getFilterIdsFromUrl() {
        const current = router.current || {};
        const journalId = current.journal_id ? Number(current.journal_id) : false;
        const segment1Id = current.segment1_id ? Number(current.segment1_id) : false;
        const segment2Id = current.segment2_id ? Number(current.segment2_id) : false;
        return { journalId, segment1Id, segment2Id };
    }

    async loadData() {
        this.state.loading = true;
        this.state.error = null;
        try {
            //let { journalId, segment1Id } = this.getFilterIdsFromUrl();

            //if (!journalId && !segment1Id) {
            // Nothing in the URL yet - this is the first load coming
            // from the wizard, so fall back to the action params.
            //   const actionParams = (this.props.action && this.props.action.params) || {};
            //  journalId = actionParams.journal_id || false;
            //  segment1Id = actionParams.segment1_id || false;
            //}

            const actionParams = (this.props.action && this.props.action.params) || {};

            let journalId;
            let segment1Id;
            let segment2Id;

            if (actionParams.from_wizard) {
                // New filters selected from the wizard.
                // ALWAYS use these values instead of old URL values.
                journalId = actionParams.journal_id || false;
                segment1Id = actionParams.segment1_id || false;
                segment2Id = actionParams.segment2_id || false;
            } else {
                // Normal dashboard reload / browser refresh.
                // Read filters from URL.
                ({ journalId, segment1Id, segment2Id } = this.getFilterIdsFromUrl());
            }

            const data = await this.orm.call(
                "cash.position.wizard",
                "get_dashboard_data",
                [journalId, segment1Id, segment2Id]
            );

            this.state.journalId = journalId;
            this.state.segment1Id = segment1Id;
            this.state.segment2Id = segment2Id;
            this.state.grouped = data.grouped;
            this.state.groups = data.groups || [];
            this.state.rows = data.rows || [];
            this.state.grandTotal = data.grand_total || 0;
            this.state.currencyName = data.currency_name || "";
            this.state.asOfDate = data.as_of_date || "";
            this.state.collapsedGroups = {};

            // Mirror the resolved filters into the URL so a refresh from
            // here on reads them back via getFilterIdsFromUrl() above.
            router.pushState({
                journal_id: journalId || undefined,
                segment1_id: segment1Id || undefined,
                segment2_id: segment2Id || undefined,
            });
        } catch (error) {
            this.state.error =
                (error.data && error.data.message) ||
                error.message ||
                "Unable to load cash position data.";
        } finally {
            this.state.loading = false;
        }
    }

    formatAmount(value) {
        if (value === null || value === undefined) {
            return "—";
        }
        const formatted = new Intl.NumberFormat("en-US", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        }).format(value);
        return this.state.currencyName ? `${formatted} ${this.state.currencyName}` : formatted;
    }

    isGroupCollapsed(journalId) {
        return !!this.state.collapsedGroups[journalId];
    }

    toggleGroup(journalId) {
        this.state.collapsedGroups[journalId] = !this.state.collapsedGroups[journalId];
    }

    expandAll() {
        this.state.collapsedGroups = {};
    }

    collapseAll() {
        const collapsed = {};
        for (const group of this.state.groups) {
            collapsed[group.journal_id] = true;
        }
        this.state.collapsedGroups = collapsed;
    }

    onRefresh() {
        this.loadData();
    }

    onPrint() {
        window.print();
    }

    async onExportPdf() {
        // Create a fresh wizard record right now, carrying the current
        // filters, so the report always has a valid record to bind to -
        // regardless of what happened to the original filter-screen wizard.
        const ids = await this.orm.create("cash.position.wizard", [{
            journal_id: this.state.journalId || false,
            segment1: this.state.segment1Id || false,
            segment2: this.state.segment2Id || false,
        }]);
        await this.actionService.doAction("tbip_cash_management.action_report_cash_position", {
            additionalContext: { active_ids: ids },
        });
    }

    onExportXlsx() {
        const query = new URLSearchParams();
        if (this.state.journalId) {
            query.set("journal_id", this.state.journalId);
        }
        if (this.state.segment1Id) {
            query.set("segment1_id", this.state.segment1Id);
        }
        if (this.state.segment2Id) {
            query.set("segment2_id", this.state.segment2Id);
        }
        window.open(`/cash_position/export_xlsx?${query.toString()}`, "_blank");
    }

    onBackToFilters() {
        this.actionService.doAction("tbip_cash_management.action_cash_position_wizard", {
            clearBreadcrumbs: true,
        });
    }
}

registry.category("actions").add("cash_position_dashboard", CashPositionDashboard);