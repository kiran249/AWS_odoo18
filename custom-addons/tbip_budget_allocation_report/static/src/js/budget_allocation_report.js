/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { Component, onWillStart, useExternalListener, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { formatFloat, formatMonetary } from "@web/views/fields/formatters";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

// Same divisors / suffixes as tbip_budget_plan (budget_matrix.js) and
// tbip_monetary_formatter (monetary_field_patch.js).
const FORMAT_DIVISORS = {
    default: { divisor: 1, suffix: "" },
    k: { divisor: 1000, suffix: "K" },
    m: { divisor: 1000000, suffix: "M" },
    b: { divisor: 1000000000, suffix: "B" },
};

const REPORT_MODEL = "tbip.budget.allocation.report";
// Final Distribution / Already Allocated / Actual Spent /
// Unallocated Budget / Allocated Budget (Allocated Budget tab)
const AMOUNT_KEYS = [
    "final_distributed_amount",
    "already_allocated_amount",
    "actual_spent_amount",
    "unallocated_budget_amount",
    "allocated_budget_amount",
];

/** Normalise a server line (and its optional pre-loaded children). */
function processLine(line) {
    const children = line.lines || [];
    return {
        ...line,
        lines: children.map(processLine),
        loaded: children.length > 0 || !line.unfoldable,
        isFolded: true,
        loading: false,
    };
}

export class BudgetAllocationReport extends Component {
    static template = "tbip_budget_allocation_report.Report";
    static components = { Layout };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.ui = useService("ui");
        this.notification = useService("notification");

        const ctx = this.props.action.context || {};
        this.wizardId = ctx.wizard_id || false;
        this.options = ctx.report_options || {};
        this.amountKeys = AMOUNT_KEYS;
        this.display = { controlPanel: {}, searchPanel: false };

        this.state = useState({
            loaded: false,
            busy: false,
            context: {},
            viewType: "account",
            lines: [],
            totals: {},
            // Organisation view: account columns + their totals
            columns: [],
            columnTotals: [],
            // null = all amounts, else the index of one amount column (0 .. 4)
            yearIndex: null,
            empty: false,
            error: false,
        });

        // ---- Monetary format (systray "In K / M / B") ----------------
        // Initial value read from the shared monetary_formatter service,
        // then kept in sync through the global "monetary-format-changed"
        // event (fired by the systray dropdown and by the Budget Plan).
        const mfService = this.env.services.monetary_formatter;
        this.mfState = useState({
            format: "default",
            scaling: "fixed",
            decimalPlaces: 2,
        });
        if (mfService) {
            const current = mfService.getFormat();
            if (current && FORMAT_DIVISORS[current]) {
                this.mfState.format = current;
            }
            this.mfState.scaling = mfService.getScaling();
            this.mfState.decimalPlaces = mfService.getDecimalPlaces();
        }
        useExternalListener(window, "monetary-format-changed", (ev) => {
            const detail = ev.detail || {};
            if (detail.format && FORMAT_DIVISORS[detail.format]) {
                this.mfState.format = detail.format;
            }
            if (detail.scaling !== undefined) {
                this.mfState.scaling = detail.scaling;
            }
            if (detail.decimalPlaces !== undefined) {
                this.mfState.decimalPlaces = detail.decimalPlaces;
            }
        });

        onWillStart(() => this.loadReport());
    }

    async loadReport() {
        try {
            const data = await this.orm.call(REPORT_MODEL, "get_report_data", [this.options]);
            this.state.context = data.context;
            if (data.context.amount_keys) {
                this.amountKeys = data.context.amount_keys;
            }
            this.state.viewType = data.view_type || "account";
            this.state.empty = data.empty;
            this.state.lines = data.lines.map(processLine);
            this.state.totals = data.totals;
            this.state.columns = data.columns || [];
            this.state.columnTotals = data.column_totals || [];
        } catch (e) {
            this.state.error = e.data?.message || e.message || _t("The report could not be loaded.");
        }
        this.state.loaded = true;
    }

    get isOrganisationView() {
        return this.state.viewType === "organisation";
    }

    /** Amount indexes currently displayed in the Organisation matrix. */
    get visibleYears() {
        if (this.state.yearIndex === null) {
            return this.amountKeys.map((_key, index) => index);
        }
        return [this.state.yearIndex];
    }

    /** Report header year: an allocation report covers one fiscal year, the
     *  switch selects an amount type, so the year never changes. */
    get budgetYearLabel() {
        return this.state.context.budget_year;
    }

    setYear(index) {
        this.state.yearIndex = index;
    }

    colAmount(line, colIndex, yearIndex) {
        return ((line.col_amounts || [])[colIndex] || [])[yearIndex] || 0;
    }

    // ------------------------------------------------------------------
    // Formatting
    // ------------------------------------------------------------------
    /**
     * Display-only formatting of every amount in the report (lines,
     * parent / subtotal rows, totals, Organisation matrix cells).
     * Uses the same divisor / suffix / scaling rules as the Budget Plan;
     * the underlying values are never modified.
     */
    formatAmount(value) {
        const numValue = parseFloat(value || 0) || 0;
        const { format, scaling, decimalPlaces } = this.mfState;
        const formatInfo = FORMAT_DIVISORS[format];
        const raw = () =>
            formatMonetary(numValue, {
                currencyId: this.state.context.currency_id,
                noSymbol: true,
            });

        if (!formatInfo || format === "default") {
            return raw();
        }
        // Threshold-Based: only abbreviate when the value reaches the unit.
        // Fixed Unit: always divide by the unit regardless of magnitude.
        if (scaling !== "fixed" && Math.abs(numValue) < formatInfo.divisor) {
            return raw();
        }
        const divided = numValue / formatInfo.divisor;
        return `${formatFloat(divided, { digits: [16, decimalPlaces] })}${formatInfo.suffix}`;
    }

    amountClass(value) {
        return value ? "" : "o_tbip_bar_zero";
    }

    indentStyle(line) {
        return `padding-left: ${4 + 20 * (line.level - 1)}px;`;
    }

    isMakeup(line) {
        return line.kind === "org" || line.kind === "dim";
    }

    // ------------------------------------------------------------------
    // Fold / unfold
    // ------------------------------------------------------------------
    async _loadChildren(line) {
        if (line.drill === "accounts") {
            return this.orm.call(REPORT_MODEL, "get_children", [
                this.options,
                line.account_id,
                line.level + 1,
            ]);
        }
        if (line.drill === "org") {
            // Organisation view: child Organisations / accounts / segments
            return this.orm.call(REPORT_MODEL, "get_org_lines", [
                this.options,
                line.org_id,
                line.account_id || false,
                line.level + 1,
            ]);
        }
        if (line.drill === "makeup") {
            return this.orm.call(REPORT_MODEL, "get_makeup", [
                this.options,
                line.makeup_key,
                line.level + 1,
            ]);
        }
        return [];
    }

    async toggleLine(line) {
        if (!line.unfoldable || line.loading) {
            return;
        }
        if (line.isFolded && !line.loaded) {
            line.loading = true;
            try {
                const children = await this._loadChildren(line);
                line.lines = children.map(processLine);
                line.loaded = true;
            } finally {
                line.loading = false;
            }
        }
        line.isFolded = !line.isFolded;
    }

    onCaretKeydown(ev, line) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.toggleLine(line);
        }
    }

    async unfoldAll() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            // one round trip for the whole filtered tree (makeup included)
            const lines = await this.orm.call(REPORT_MODEL, "get_all_lines", [this.options]);
            const expand = (items) =>
                items.map((l) => {
                    const line = processLine(l);
                    line.lines = expand(l.lines || []);
                    line.loaded = true;
                    line.isFolded = !line.unfoldable;
                    return line;
                });
            this.state.lines = expand(lines);
        } finally {
            this.state.busy = false;
        }
    }

    // ------------------------------------------------------------------
    // Print (same approach as tbip_account_parent: PDF = report action,
    // XLSX = controller download). The whole tree is printed; the
    // Organisation view follows the selected amount type, and the PDF uses the
    // current K / M / B format.
    // ------------------------------------------------------------------
    get printOptions() {
        return {
            year_index: this.state.yearIndex,
            format: this.mfState.format,
            scaling: this.mfState.scaling,
            decimal_places: this.mfState.decimalPlaces,
        };
    }

    async onClickPrintPdf() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const action = await this.orm.call(REPORT_MODEL, "action_print_pdf", [
                this.options,
                this.printOptions,
            ]);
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
                url: "/tbip_budget_allocation_report/xlsx",
                data: {
                    options: JSON.stringify(this.options),
                    print_options: JSON.stringify(this.printOptions),
                },
            });
        } finally {
            this.ui.unblock();
            this.state.busy = false;
        }
    }

    foldAll() {
        const fold = (items) => {
            for (const line of items) {
                line.isFolded = true;
                fold(line.lines);
            }
        };
        fold(this.state.lines);
    }
}

registry.category("actions").add("tbip_budget_allocation_report", BudgetAllocationReport);