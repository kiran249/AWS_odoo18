/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { Component, onWillStart, useExternalListener, useState } from "@odoo/owl";

const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// The scales of the systray "In (Default) / In K / In M / In B" selector
// (tbip_monetary_formatter).
const SCALES = {
    default: { divisor: 1, suffix: "", word: "" },
    k: { divisor: 1e3, suffix: "K", word: _t("Thousand") },
    m: { divisor: 1e6, suffix: "M", word: _t("Million") },
    b: { divisor: 1e9, suffix: "B", word: _t("Billion") },
};

// Tier I consolidation status of a ministry or province (FPDD FIN.P10).
const SUBMISSION_STATUS = {
    approved: { label: _t("Approved by Treasury"), css: "o_tcp_status_approved" },
    pending: { label: _t("Pending at Treasury"), css: "o_tcp_status_pending" },
    draft: { label: _t("Draft consolidation"), css: "o_tcp_status_draft" },
    missing: { label: _t("Not consolidated"), css: "o_tcp_status_missing" },
};

const ORG_TYPES = {
    both: { label: _t("Revenue & Expenditure"), css: "o_tcp_type_both" },
    revenue: { label: _t("Revenue Only"), css: "o_tcp_type_revenue" },
    expenditure: { label: _t("Expenditure Only"), css: "o_tcp_type_expenditure" },
    none: { label: _t("No Plans"), css: "o_tcp_type_none" },
};

export class CashPlanDashboard extends Component {
    static template = "tbip_cash_plan_dashboard.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        // Amounts follow the systray scale selector when it is installed;
        // without it they are shown in full.
        const formatter = this.env.services.monetary_formatter;

        this.state = useState({
            loading: true,
            error: null,
            data: null,
            // Filters as chosen on screen; applied with Apply.
            fiscalYears: [],
            organisations: [],
            fiscalYearId: false,
            planType: "annual",
            periodType: "quarter",
            quarter: 0,
            month: 0,
            // The table lists the organisations under the Parent
            // Organisation, or under the one Organisation chosen beneath it.
            parentId: false,
            orgId: false,
            // Public debt: loan and grant inflows with revenue, debt servicing
            // with expenditure (FPDD FIN.P10.2.03 / .04).
            includeDebt: true,
            // Time Period and quarter of the figures shown: the table's
            // columns follow them, not the filters still being edited.
            applied: { planType: "annual", periodType: "quarter", quarter: 0 },
            // Lines of the Monthly Cash Plan opened on their organisations.
            monthlyOpen: { revenue: false, expenditure: false, net: false },
            // Submission Status card opened.
            submissionOpen: false,
            scale: (formatter && formatter.getFormat()) || "default",
            scaling: (formatter && formatter.getScaling()) || "fixed",
            decimalPlaces: formatter ? formatter.getDecimalPlaces() : 2,
        });
        useExternalListener(window, "monetary-format-changed", (ev) => {
            this.state.scale = ev.detail.format || "default";
            if (ev.detail.scaling !== undefined) {
                this.state.scaling = ev.detail.scaling;
            }
            if (ev.detail.decimalPlaces !== undefined) {
                this.state.decimalPlaces = ev.detail.decimalPlaces;
            }
        });

        onWillStart(async () => {
            const filters = await this.orm.call("cash.plan.dashboard", "get_filters", []);
            this.state.fiscalYears = filters.fiscal_years || [];
            this.state.organisations = filters.organisations || [];
            this.state.fiscalYearId = filters.default_fiscal_year_id || false;
            await this._fetch();
        });
    }

    // ------------------------------------------------------------------
    // Data
    // ------------------------------------------------------------------

    /** The organisation the page is narrowed to: the Organisation chosen,
     * else the Parent Organisation, else none (the nation). */
    get scopeId() {
        return this.state.orgId || this.state.parentId || false;
    }

    async _fetch() {
        if (!this.state.fiscalYearId) {
            this.state.loading = false;
            this.state.data = null;
            this.state.error = _t("No fiscal year has approved cash plans yet.");
            return;
        }
        this.state.loading = true;
        try {
            const result = await this.orm.call("cash.plan.dashboard", "get_dashboard", [], {
                fiscal_year_id: this.state.fiscalYearId,
                plan_type: this.state.planType,
                period_type: this.state.periodType,
                quarter: Number(this.state.quarter) || 0,
                month: Number(this.state.month) || 0,
                org_id: this.scopeId,
                include_debt: this.state.includeDebt,
            });
            this.state.error = result.error || null;
            this.state.data = result.error ? null : result;
            this.state.applied = {
                planType: this.state.planType,
                periodType: this.state.periodType,
                quarter: Number(this.state.quarter) || 0,
            };
        } finally {
            this.state.loading = false;
        }
    }

    get data() {
        return this.state.data || {};
    }

    get kpi() {
        return this.data.kpi || { change: {} };
    }

    get fiscalYear() {
        return this.state.fiscalYears.find((fy) => fy.id === this.state.fiscalYearId);
    }

    /** Month names in fiscal-year order, from the year's start month. */
    get monthLabels() {
        const start = this.fiscalYear && this.fiscalYear.date_from
            ? Number(this.fiscalYear.date_from.slice(5, 7)) - 1
            : 0;
        return MONTH_NAMES.map((_name, index) => MONTH_NAMES[(start + index) % 12]);
    }

    get quarterOptions() {
        const labels = this.monthLabels;
        return [1, 2, 3, 4].map((q) => ({
            value: q,
            label: `Q${q} (${labels[(q - 1) * 3]} – ${labels[(q - 1) * 3 + 2]})`,
        }));
    }

    /** Months of the chosen quarter, or all twelve. */
    get monthOptions() {
        const labels = this.monthLabels;
        const quarter = Number(this.state.quarter) || 0;
        const positions = quarter
            ? [0, 1, 2].map((i) => (quarter - 1) * 3 + i)
            : [...Array(12).keys()];
        return positions.map((p) => ({ value: p + 1, label: labels[p] }));
    }

    _indent(name, depth) {
        return "   ".repeat(Math.max(depth, 0)) + name;
    }

    /** Parent Organisation: the ministries and provinces and the tiered
     * organisations beneath them, indented in tree order. */
    get parentOptions() {
        return this.state.organisations
            .filter((org) => org.tiered)
            .map((org) => ({ id: org.id, label: this._indent(org.name, org.depth) }));
    }

    /** Organisation: every organisation beneath the Parent Organisation, at
     * any depth and tiered or not (as on the Commitment & Obligation
     * Dashboard); every organisation when no parent is chosen. */
    get organisationOptions() {
        const parentId = this.state.parentId || false;
        const parent = this.state.organisations.find((org) => org.id === parentId);
        const base = parent ? parent.tree_depth + 1 : 0;
        return this.state.organisations
            .filter((org) => !parentId || org.ancestor_ids.includes(parentId))
            .map((org) => ({ id: org.id, label: this._indent(org.name, org.tree_depth - base) }));
    }

    get parentName() {
        const parent = this.state.organisations.find((org) => org.id === this.state.parentId);
        return parent ? parent.name : "";
    }

    isActiveQuarter(index) {
        const positions = this.data.positions || [];
        if (positions.length === 12) {
            return false;
        }
        return positions.some((p) => Math.floor(p / 3) === index);
    }

    /** The table's period columns: Q1–Q4, or with Time Period = Month the
     * months of the chosen quarter (all twelve for All Quarters). */
    get periodColumns() {
        const { periodType, quarter } = this.state.applied;
        if (periodType !== "month") {
            return [0, 1, 2, 3].map((q) => ({ key: `q${q}`, month: false, index: q, label: `Q${q + 1}` }));
        }
        const labels = this.monthLabels;
        const positions = quarter
            ? [0, 1, 2].map((i) => (quarter - 1) * 3 + i)
            : [...Array(12).keys()];
        return positions.map((p) => ({ key: `m${p}`, month: true, index: p, label: labels[p] }));
    }

    cellValue(block, column) {
        return (column.month ? block.months : block.quarters)[column.index];
    }

    isActiveColumn(column) {
        if (!column.month) {
            return this.isActiveQuarter(column.index);
        }
        const positions = this.data.positions || [];
        return positions.length !== 12 && positions.includes(column.index);
    }

    get monthlyLines() {
        return [
            { kind: "revenue", label: _t("Revenue Cash Plan") },
            { kind: "expenditure", label: _t("Expenditure Cash Plan") },
            { kind: "net", label: _t("Net Cash Flow") },
        ];
    }

    toggleMonthly(kind) {
        this.state.monthlyOpen[kind] = !this.state.monthlyOpen[kind];
    }

    /** The organisations behind a Monthly Cash Plan line: those that collect
     * revenue, those that spend, or all of them for the net. */
    monthlyOrgRows(kind) {
        const rows = this.data.org_rows || [];
        if (kind === "revenue") {
            return rows.filter((row) => this.hasRevenue(row));
        }
        if (kind === "expenditure") {
            return rows.filter((row) => this.hasExpenditure(row));
        }
        return rows;
    }

    get submissions() {
        return this.data.submissions || { rows: [], included: 0, expected: 0 };
    }

    /** Ministries or provinces whose expenditure is not counted yet. */
    get missingSubmissions() {
        return this.submissions.expected - this.submissions.included;
    }

    submissionStatus(row) {
        return SUBMISSION_STATUS[row.status] || SUBMISSION_STATUS.missing;
    }

    /** The figures on screen were read from the Monthly Cash Plans. */
    get isMonthlyApplied() {
        return this.state.applied.planType === "monthly";
    }

    /** A month's Monthly Consolidated Cash Plan status: approved months use
     * the monthly figures, the others the annual figure. */
    monthStatus(status) {
        if (status === "approved") {
            return { icon: "fa-check-circle text-success", title: _t("Approved by Treasury: monthly figures used") };
        }
        if (status === "pending") {
            return { icon: "fa-clock-o text-primary", title: _t("Pending at Treasury") };
        }
        return {
            icon: "fa-circle-o text-muted",
            title: status === "draft"
                ? _t("Draft consolidation: annual figure used")
                : _t("Not consolidated: annual figure used"),
        };
    }

    toggleSubmissions() {
        this.state.submissionOpen = !this.state.submissionOpen;
    }

    orgType(row) {
        return ORG_TYPES[row.org_type] || ORG_TYPES.none;
    }

    hasRevenue(row) {
        return row.org_type === "both" || row.org_type === "revenue";
    }

    hasExpenditure(row) {
        return row.org_type === "both" || row.org_type === "expenditure";
    }

    // ------------------------------------------------------------------
    // Filters
    // ------------------------------------------------------------------

    onFilter(key, ev) {
        let value = ev.target.value;
        if (["fiscalYearId", "parentId", "orgId", "quarter", "month"].includes(key)) {
            value = Number(value) || (key === "quarter" || key === "month" ? 0 : false);
        }
        this.state[key] = value;
        if (key === "quarter") {
            this.state.month = 0;
        }
        if (key === "parentId") {
            this.state.orgId = false;
        }
    }

    onIncludeDebt(ev) {
        this.state.includeDebt = ev.target.checked;
    }

    setPeriodType(type) {
        this.state.periodType = type;
        if (type === "quarter") {
            this.state.month = 0;
        }
    }

    async apply() {
        await this._fetch();
    }

    async reset() {
        this.state.planType = "annual";
        this.state.periodType = "quarter";
        this.state.quarter = 0;
        this.state.month = 0;
        this.state.parentId = false;
        this.state.orgId = false;
        this.state.includeDebt = true;
        await this.apply();
    }

    // ------------------------------------------------------------------
    // Drill down and links
    // ------------------------------------------------------------------

    /** Opens an organisation: it becomes the Parent Organisation and the
     * table lists the organisations beneath it. False goes back to the
     * nation. */
    async drill(orgId) {
        this.state.parentId = orgId || false;
        this.state.orgId = false;
        await this._fetch();
    }

    openPlans(kind, orgId) {
        const domain = [
            ["fiscal_year_id", "=", this.state.fiscalYearId],
            ["state", "=", "approved"],
        ];
        if (kind) {
            domain.push(["plan_type", "=", kind]);
        } else {
            domain.push(["plan_type", "in", ["revenue", "expenditure"]]);
        }
        const scope = orgId || this.scopeId;
        if (scope) {
            domain.push(["segment1", "child_of", scope]);
        }
        const monthly = this.state.planType === "monthly";
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Approved Cash Plans"),
            res_model: monthly ? "monthly.cash.plan" : "annual.cash.plan",
            views: [[false, "list"], [false, "form"]],
            domain,
            context: { show_parent_account: true, create: false },
        });
    }

    /** The organisation table as a CSV file, in full amounts. */
    exportTable() {
        const columns = this.periodColumns;
        const labels = [_t("Annual"), ...columns.map((c) => c.label)];
        const header = [
            _t("Organisation"), _t("Org Type"),
            ...labels.map((c) => `${_t("Revenue")} ${c}`),
            ...labels.map((c) => `${_t("Expenditure")} ${c}`),
            ...labels.map((c) => `${_t("Net")} ${c}`),
        ];
        const figures = (block) => [block.annual, ...columns.map((c) => this.cellValue(block, c))];
        const line = (name, type, row) => [
            name, type,
            ...figures(row.revenue), ...figures(row.expenditure), ...figures(row.net),
        ];
        const rows = [header];
        for (const row of this.data.org_rows || []) {
            rows.push(line(row.name, this.orgType(row).label, row));
        }
        rows.push(line(this.totalLabel, "", this.data.org_total));
        const csv = rows
            .map((cells) => cells.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(","))
            .join("\n");
        const url = URL.createObjectURL(new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = `treasury_cash_planning_${(this.data.fiscal_year || {}).name || ""}.csv`;
        link.click();
        URL.revokeObjectURL(url);
    }

    // ------------------------------------------------------------------
    // Formatting
    // ------------------------------------------------------------------

    get scale() {
        return SCALES[this.state.scale] || SCALES.default;
    }

    /** "LAK Billion" when every amount is divided by the unit (Fixed Unit),
     * otherwise the currency alone: amounts are in full, or carry their own
     * K / M / B (Threshold-Based). */
    get unitLabel() {
        const currency = (this.data.currency && this.data.currency.name) || "";
        if (this.scale.divisor > 1 && this.state.scaling === "fixed") {
            return `${currency} ${this.scale.word}`.trim();
        }
        return currency;
    }

    /** An amount in the selected scale. Fixed Unit divides every amount;
     * Threshold-Based divides only those that reach the unit and marks them
     * with K / M / B. */
    fmt(amount) {
        const { divisor, suffix } = this.scale;
        const raw = amount || 0;
        const fixed = this.state.scaling === "fixed";
        const scaled = divisor > 1 && (fixed || Math.abs(raw) >= divisor);
        const decimals = this.state.decimalPlaces ?? 2;
        const value = (scaled ? raw / divisor : raw).toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
        return scaled && !fixed ? `${value}${suffix}` : value;
    }

    netClass(amount) {
        return amount < 0 ? "o_tcp_negative" : amount > 0 ? "o_tcp_positive" : "";
    }

    get scopeName() {
        return this.data.scope ? this.data.scope.name : "";
    }

    get totalLabel() {
        return this.scopeName ? `${_t("Total")} (${this.scopeName})` : _t("Total");
    }

    changeLabel(pct) {
        if (pct === null || pct === undefined) {
            return "—";
        }
        return `${Math.abs(pct).toLocaleString(undefined, { maximumFractionDigits: 1 })}%`;
    }

    get openingSourceLabel() {
        return {
            treasury: _t("From the Treasury bank and cash accounts"),
            organisation: _t("From this organisation's Treasury bank and cash accounts"),
            none: _t("Choose the Treasury accounts in Settings › Treasury Cash Planning"),
        }[this.kpi.opening_source] || "";
    }
}

registry.category("actions").add("tbip_cash_plan_dashboard.action", CashPlanDashboard);
