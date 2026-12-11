/** @odoo-module **/

import { Component, useState, onMounted, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { formatFloat } from "@web/views/fields/formatters";
import { parseFloat as odooParseFloat } from "@web/views/fields/parsers";

export class BudgetMatrixWidget extends Component {
    static template = "tbip_budget_plan.BudgetMatrixWidget";
    static props = { ...standardFieldProps };

    setup() {
        this.ui = useState({ collapsed: {} });
        this.matrixFormat = useState({
            format: "default",
            scaling: "fixed",
            decimalPlaces: 2,
        });
        this.matrixFormatOptions = [
            { value: "default", label: "Default" },
            { value: "k", label: "In K" },
            { value: "m", label: "In M" },
            { value: "b", label: "In B" },
        ];
        this.FORMAT_DIVISORS = {
            default: { divisor: 1, suffix: "" },
            k: { divisor: 1000, suffix: "K" },
            m: { divisor: 1000000, suffix: "M" },
            b: { divisor: 1000000000, suffix: "B" },
        };

        // Listen for systray monetary format changes (from tbip_monetary_formatter)
        this._mfSelfTriggered = false;
        this._onGlobalFormatChanged = (ev) => {
            if (this._mfSelfTriggered) {
                this._mfSelfTriggered = false;
                return;
            }
            const format = ev.detail?.format;
            if (format && this.FORMAT_DIVISORS[format]) {
                this.matrixFormat.format = format;
                // Keep the stored per-plan field in sync with global changes.
                this._writeStoredFormat(format);
            }
            if (ev.detail?.scaling !== undefined) {
                this.matrixFormat.scaling = ev.detail.scaling;
            }
            if (ev.detail?.decimalPlaces !== undefined) {
                this.matrixFormat.decimalPlaces = ev.detail.decimalPlaces;
            }
        };

        onMounted(() => {
            window.addEventListener(
                "monetary-format-changed",
                this._onGlobalFormatChanged
            );
            // Seed the dropdown from the stored per-plan field first.
            const storedFormat = this.storedFormat;
            if (storedFormat && this.FORMAT_DIVISORS[storedFormat]) {
                this.matrixFormat.format = storedFormat;
            }
            // Sync initial format from monetary_formatter service if available
            try {
                const mfService = this.env.services["monetary_formatter"];
                if (mfService) {
                    // Only let the global service override when the plan has no
                    // explicit stored format yet (keeps per-plan choice sticky).
                    const currentFormat = mfService.getFormat();
                    if (
                        (!storedFormat || storedFormat === "default") &&
                        currentFormat &&
                        this.FORMAT_DIVISORS[currentFormat]
                    ) {
                        this.matrixFormat.format = currentFormat;
                    }
                    if (mfService.getScaling) {
                        this.matrixFormat.scaling = mfService.getScaling();
                    }
                    if (mfService.getDecimalPlaces) {
                        this.matrixFormat.decimalPlaces = mfService.getDecimalPlaces();
                    }
                }
            } catch (e) {
                // Service not available — keep default
            }
        });

        onWillUnmount(() => {
            window.removeEventListener(
                "monetary-format-changed",
                this._onGlobalFormatChanged
            );
        });
    }

    // --- Data access ---

    get matrixData() {
        return this.props.record.data[this.props.name] || {};
    }

    /**
     * The per-plan stored format field (matrix_display_format).
     */
    get storedFormat() {
        return this.props.record.data.matrix_display_format;
    }

    /**
     * Persist the chosen format back to the stored field so it saves
     * with the plan and the readonly form field stays in sync.
     * Uses { save: false } so it only updates in-memory (repaints the
     * readonly field) without a save round-trip that would lag the matrix.
     */
    _writeStoredFormat(format) {
        if (!("matrix_display_format" in this.props.record.data)) {
            return;
        }
        if (this.storedFormat === format) {
            return;
        }
        this.props.record.update(
            { matrix_display_format: format },
            { save: false }
        );
    }

    get rows() { return this.matrixData.rows || []; }

    
    get columns() { return this.matrixData.columns || []; }
    get values() { return this.matrixData.values || {}; }
    get hasData() { return this.rows.length > 0 && this.columns.length > 0; }

    /**
     * Precomputed cell values for the entire matrix.
     * This getter runs once per render cycle (OWL caches getters per render).
     * Returns { "rowId:colId": number, "rowId:total": number }
     */
    get computedCells() {
        const cache = {};
        const rows = this.rows;
        const columns = this.columns;
        const values = this.values;

        // For each column, build a code→value map that resolves formulas
        // using topological order (leaf rows first).
        for (const col of columns) {
            const ck = String(col.id);

            // Step 1: Seed non-formula values
            const codeMap = {};
            for (const row of rows) {
                if (!row.code) continue;
                if (!row.formula) {
                    const rv = values[String(row.id)];
                    codeMap[row.code] = (rv && rv[ck]) || 0;
                }
            }

            // Step 2: Resolve formula rows (deepest level first)
            const formulaRows = rows
                .filter(r => r.code && r.formula)
                .sort((a, b) => (b.level || 0) - (a.level || 0));

            for (const row of formulaRows) {
                codeMap[row.code] = this._evalFormula(row.formula, codeMap);
            }

            // Step 3: Store in cache
            for (const row of rows) {
                const key = `${row.id}:${col.id}`;
                if (row.formula) {
                    cache[key] = codeMap[row.code] || 0;
                } else {
                    const rv = values[String(row.id)];
                    cache[key] = (rv && rv[ck]) || 0;
                }
            }
        }

        // Step 4: Compute row totals
        for (const row of rows) {
            let total = 0;
            for (const col of columns) {
                total += cache[`${row.id}:${col.id}`] || 0;
            }
            cache[`${row.id}:total`] = total;
        }

        return cache;
    }

    get visibleRows() {
        const result = [];
        const hiddenParents = new Set();
        for (const row of this.rows) {
            if (hiddenParents.has(row.id)) {
                if (row.children && row.children.length) {
                    for (const cid of row.children) hiddenParents.add(cid);
                }
                continue;
            }
            result.push(row);
            if (this.ui.collapsed[row.id] && row.children && row.children.length) {
                for (const cid of row.children) hiddenParents.add(cid);
            }
        }
        return result;
    }

    // --- Formula evaluation ---

    _evalFormula(formula, codeMap) {
        if (!formula) return 0;
        const codes = Object.keys(codeMap).sort((a, b) => b.length - a.length);
        let expr = formula;
        for (const code of codes) {
            const regex = new RegExp(
                '(?<![A-Za-z0-9])' + this._escapeRegex(code) + '(?![A-Za-z0-9])',
                'g'
            );
            expr = expr.replace(regex, String(codeMap[code] || 0));
        }
        if (!/^[\d\s+\-*/().]+$/.test(expr)) {
            console.warn('Invalid formula expression:', expr);
            return 0;
        }
        try {
            const result = new Function('return (' + expr + ')')();
            return isFinite(result) ? result : 0;
        } catch (e) {
            console.warn('Formula evaluation error:', formula, e);
            return 0;
        }
    }

    _escapeRegex(str) {
        return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }

    // --- Cell helpers (cache-backed) ---

    getCellValue(rowId, colId) {
        return this.computedCells[`${rowId}:${colId}`] || 0;
    }

    isReadonlyRow(row) {
        return row.is_computed || !!row.formula;
    }

    getRowTotal(rowId) {
        return this.computedCells[`${rowId}:total`] || 0;
    }

    formatNumber(value) {
        return formatFloat(parseFloat(value || 0), { digits: [16, 2] });
    }

    /**
     * Parse a locale-formatted string back to a number.
     * Uses Odoo's parseFloat which respects user's language settings.
     */
    parseLocaleNumber(str) {
        if (!str) return 0;
        try {
            return odooParseFloat(str);
        } catch {
            const cleaned = String(str).replace(/[^\d.\-]/g, '');
            return parseFloat(cleaned) || 0;
        }
    }

    // --- Row display helpers ---

    hasChildren(row) {
        return row.children && row.children.length > 0;
    }

    isCollapsed(row) {
        return !!this.ui.collapsed[row.id];
    }

    getRowClass(row) {
        const cls = [];
        if (row.is_computed) cls.push("budget-computed-row");
        if (row.formula) cls.push("budget-formula-row");
        if (row.level === 0) cls.push("budget-level-0");
        return cls.join(" ");
    }

    getRowStyle(row) {
        const parts = [];
        if (row.row_color) {
            parts.push(`background-color: ${row.row_color} !important`);
        }
        const style = row.text_style || 'normal';
        if (style === 'bold' || style === 'bold_italic') {
            parts.push('font-weight: 700');
        }
        if (style === 'italic' || style === 'bold_italic') {
            parts.push('font-style: italic');
        }
        if (style === 'underline') {
            parts.push('text-decoration: underline');
        }
        if (style === 'strikethrough') {
            parts.push('text-decoration: line-through');
        }
        return parts.join('; ');
    }

    // --- Toggle ---

    onToggleRow(rowId) {
        this.ui.collapsed[rowId] = !this.ui.collapsed[rowId];
    }

    onExpandAll() {
        for (const row of this.rows) {
            if (this.hasChildren(row)) this.ui.collapsed[row.id] = false;
        }
    }

    onCollapseAll() {
        for (const row of this.rows) {
            if (this.hasChildren(row)) this.ui.collapsed[row.id] = true;
        }
    }

    // --- Cell editing ---

    onCellFocus(rowId, colId, ev) {
        // On focus, show raw number for editing
        const value = this.getCellValue(rowId, colId);
        ev.target.value = this.formatNumber(value);
        ev.target.select();
    }

    onCellBlur(rowId, colId, ev) {
        // On blur, show formatted display number
        const value = this.getCellValue(rowId, colId);
        ev.target.value = this.formatDisplayNumber(value);
    }

    onCellChange(rowId, colId, ev) {
        const value = this.parseLocaleNumber(ev.target.value);

        const newValues = JSON.parse(JSON.stringify(this.values));
        const rk = String(rowId);
        const ck = String(colId);
        if (!newValues[rk]) newValues[rk] = {};
        newValues[rk][ck] = value;

        this._recomputeTotals(newValues);

        this.props.record.update({
            [this.props.name]: {
                ...this.matrixData,
                values: newValues,
            },
        });
    }

    _recomputeTotals(values) {
        const computed = this.rows
            .filter((r) => r.is_computed && r.children && r.children.length)
            .sort((a, b) => b.level - a.level);

        for (const row of computed) {
            const rk = String(row.id);
            if (!values[rk]) values[rk] = {};
            for (const col of this.columns) {
                const ck = String(col.id);
                let sum = 0;
                for (const childId of row.children) {
                    const crv = values[String(childId)];
                    sum += (crv && crv[ck]) || 0;
                }
                values[rk][ck] = sum;
            }
        }
    }

    // --- Matrix Format Dropdown ---

    onMatrixFormatChange(ev) {
        const format = ev.target.value;
        this.matrixFormat.format = format;
        // Persist to the stored per-plan field.
        this._writeStoredFormat(format);
        // Dispatch event so systray and other components can sync
        this._mfSelfTriggered = true;
        window.dispatchEvent(
            new CustomEvent("monetary-format-changed", {
                detail: { format: format },
            })
        );
    }

    /**
     * Format a number for display with K/M/B abbreviation.
     * Only abbreviates if value meets the threshold.
     * Editable inputs should still use formatNumber() for raw values.
     */
    formatDisplayNumber(value) {
        const numValue = parseFloat(value || 0);
        const format = this.matrixFormat.format;
        const scaling = this.matrixFormat.scaling;
        const decimals = this.matrixFormat.decimalPlaces;
        const formatInfo = this.FORMAT_DIVISORS[format];

        if (!formatInfo || format === "default") {
            return this.formatNumber(numValue);
        }

        // Threshold-Based: only abbreviate when the value reaches the unit.
        // Fixed Unit: always divide by the unit regardless of magnitude.
        if (scaling !== "fixed" && Math.abs(numValue) < formatInfo.divisor) {
            return this.formatNumber(numValue);
        }

        const divided = numValue / formatInfo.divisor;
        const formatted = divided.toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
        return `${formatted}`;
    }
}

export const budgetMatrixWidget = {
    component: BudgetMatrixWidget,
    supportedTypes: ["json"],
};

registry.category("fields").add("budget_matrix", budgetMatrixWidget);
