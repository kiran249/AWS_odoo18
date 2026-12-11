/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { formatFloat } from "@web/core/utils/numbers";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { Component, useState, onWillStart } from "@odoo/owl";

/**
 * Budget Availability Check.
 *
 * Pick a fiscal year, an Organization and any other segments (Budget Code
 * optional), and see for every matching combination what was distributed (T1 distribution), what has been
 * allocated to an approved budget, and how much of it is consumed by
 * practical spend, commitments and obligations.
 */
export class BudgetCheckDashboard extends Component {
    static template = "tbip_budget_check_dashboard.BudgetCheckDashboard";
    static components = { SelectMenu };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");

        this.state = useState({
            options: null,
            scope: {
                fiscalYearId: false,
                segments: {},
                budgetCodeId: false,
                // True after picking a combination from the list: search it
                // exactly. Any manual change to the filters clears it.
                exact: false,
            },
            scopeOpen: true,
            loading: false,
            error: null,
            data: null,
            // The list a combination was picked from, to go back to it.
            previous: null,
        });

        onWillStart(async () => {
            await this.loadOptions();
        });
    }

    // ------------------------------------------------------------------
    // Scope
    // ------------------------------------------------------------------

    async loadOptions() {
        this.state.loading = true;
        try {
            const options = await this.orm.call("budget.check.dashboard", "get_filters", []);
            this.state.options = options;
            this.state.scope.fiscalYearId = options.default_fiscal_year_id;
            options.segments.forEach((segment) => {
                this.state.scope.segments[segment.number] = false;
            });
        } finally {
            this.state.loading = false;
        }
    }

    segmentChoices(segment) {
        const choices = [{ value: false, label: _t("— None —") }];
        (segment.accounts || []).forEach((a) => {
            choices.push({ value: a.id, label: a.name });
        });
        return choices;
    }

    get budgetCodeChoices() {
        const choices = [{ value: false, label: _t("— All —") }];
        (this.state.options?.budget_codes || []).forEach((a) => {
            choices.push({ value: a.id, label: a.name });
        });
        return choices;
    }

    onFiscalYearChange(ev) {
        this.state.scope.fiscalYearId = parseInt(ev.target.value, 10) || false;
    }

    onSegmentSelect(number, value) {
        this.state.scope.segments[number] = value;
        this.state.scope.exact = false;
    }

    onBudgetCodeSelect(value) {
        this.state.scope.budgetCodeId = value;
        this.state.scope.exact = false;
    }

    clearScope() {
        Object.keys(this.state.scope.segments).forEach((number) => {
            this.state.scope.segments[number] = false;
        });
        this.state.scope.budgetCodeId = false;
        this.state.scope.exact = false;
        this.state.data = null;
        this.state.error = null;
        this.state.previous = null;
    }

    toggleScope() {
        this.state.scopeOpen = !this.state.scopeOpen;
    }

    /** One line naming the chosen combination, shown while the controls are folded. */
    get scopeSummary() {
        const options = this.state.options;
        if (!options) {
            return "";
        }
        const parts = [];
        const fy = options.fiscal_years.find((f) => f.id === this.state.scope.fiscalYearId);
        if (fy) {
            parts.push(fy.name);
        }
        const code = options.budget_codes.find((c) => c.id === this.state.scope.budgetCodeId);
        if (code) {
            parts.push(code.name);
        }
        options.segments.forEach((segment) => {
            const value = this.state.scope.segments[segment.number];
            const account = value && segment.accounts.find((a) => a.id === value);
            if (account) {
                parts.push(account.name);
            }
        });
        parts.push(_t("Control level: %s", options.control_level_label));
        return parts.join(" · ");
    }

    async search() {
        const scope = this.state.scope;
        this.state.loading = true;
        this.state.error = null;
        try {
            const result = await this.orm.call(
                "budget.check.dashboard",
                "fetch_balance",
                [scope.fiscalYearId, scope.segments, scope.budgetCodeId, scope.exact]
            );
            if (result.error) {
                this.state.data = null;
                this.state.error = result.error;
            } else {
                this.state.data = result;
                this.state.scopeOpen = false;
            }
        } catch (error) {
            this.state.data = null;
            this.notification.add(_t("Could not load the budget availability."), { type: "danger" });
            throw error;
        } finally {
            this.state.loading = false;
        }
    }

    /**
     * A combination picked from the list: put its budget code and segments in
     * the filters and search again, which now matches that one combination.
     */
    /** The Search button: a new search, so there is no list to go back to. */
    async onSearch() {
        this.state.previous = null;
        await this.search();
    }

    async pickRow(row) {
        const scope = this.state.scope;
        this.state.previous = {
            budgetCodeId: scope.budgetCodeId,
            segments: { ...scope.segments },
            data: this.state.data,
        };
        scope.budgetCodeId = row.pick_account_id || false;
        // A row can use a segment the dropdown leaves out (e.g. a project
        // with Block Entries set): add it so the picked value shows.
        (row.segments || []).forEach((seg) => {
            const option = this.state.options.segments.find((s) => s.number === seg.number);
            if (option && seg.id && !option.accounts.some((a) => a.id === seg.id)) {
                option.accounts.push({ id: seg.id, name: seg.name });
            }
        });
        Object.keys(scope.segments).forEach((number) => {
            scope.segments[number] = (row.segment_ids && row.segment_ids[number]) || false;
        });
        scope.exact = true;
        await this.search();
    }

    /** Back from a picked combination to the list it was picked from. */
    backToList() {
        const previous = this.state.previous;
        if (!previous) {
            return;
        }
        const scope = this.state.scope;
        scope.budgetCodeId = previous.budgetCodeId;
        Object.assign(scope.segments, previous.segments);
        scope.exact = false;
        this.state.data = previous.data;
        this.state.error = null;
        this.state.previous = null;
        this.state.scopeOpen = false;
    }

    // ------------------------------------------------------------------
    // Results
    // ------------------------------------------------------------------

    get totals() {
        return (this.state.data && this.state.data.totals) || {};
    }

    get rows() {
        return (this.state.data && this.state.data.rows) || [];
    }

    /** Share of the allocated budget already consumed, 0-100. */
    get consumedPct() {
        const allocated = this.totals.allocated || 0;
        if (!allocated) {
            return 0;
        }
        return Math.min(100, Math.max(0, (this.totals.consumed / allocated) * 100));
    }

    pctOf(part, whole) {
        if (!whole) {
            return 0;
        }
        return Math.min(100, Math.max(0, (part / whole) * 100));
    }

    // ------------------------------------------------------------------
    // Formatting
    // ------------------------------------------------------------------

    formatAmount(amount) {
        const currency = (this.state.data && this.state.data.currency) || {};
        const decimals = currency.decimals === undefined ? 2 : currency.decimals;
        const value = formatFloat(amount || 0, { digits: [false, decimals] });
        if (!currency.symbol) {
            return value;
        }
        return currency.position === "after"
            ? `${value} ${currency.symbol}`
            : `${currency.symbol} ${value}`;
    }

    formatPct(value) {
        return `${formatFloat(value || 0, { digits: [false, 1] })}%`;
    }

    amountClass(amount) {
        if (!amount) {
            return "text-muted";
        }
        return amount < 0 ? "o_bbd_negative" : "";
    }
}

registry.category("actions").add("tbip_budget_check_dashboard.action", BudgetCheckDashboard);
