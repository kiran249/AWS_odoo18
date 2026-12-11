/** @odoo-module **/

/**
 * ImpactPRO Header Grouping Widget (multi_header_group)
 *
 * ── What it does ──────────────────────────────────────────────────────────────
 * Adds a row of spanning "group header" <td> cells ABOVE the standard column
 * header row of any One2many / Many2many list, without touching the standard
 * list's editing, save/discard, sorting or validation behaviour.
 *
 * ── Group definition (two supported shapes) ───────────────────────────────────
 *
 *   Shape A — columns array (recommended):
 *     {"label":"2027", "columns":["planned_amount","fy_tier1_central","fy_tier1_local"]}
 *     span is auto-derived from columns.length — no manual counting needed.
 *
 *   Shape B — explicit span (backward-compat):
 *     {"label":"Q1", "span":3}
 *
 *   Optional: "color":"#3b82f6"  — background color; white text applied automatically.
 *   Blank label → plain spacer td (no colored background).
 *
 * ── Options ───────────────────────────────────────────────────────────────────
 *   groups_field   Name of a Char field on the PARENT record whose value is a
 *                  JSON array of group definitions (computed in Python).
 *                  Takes priority over `groups`.
 *
 *   groups         Static fallback array of group definitions (inline in XML).
 *
 *   row_col_count  Controls how many left columns are skipped before grouping.
 *                  THREE modes — pick whichever fits:
 *
 *                  • Omitted / not set
 *                      Auto-counts from list.columns minus grouped columns.
 *                      Best default — works for dynamic segment visibility.
 *
 *                  • A plain number:   row_col_count: 3
 *                      Used directly as a static integer. Fast, predictable.
 *                      Use when the left column count never changes.
 *
 *                  • A field name:     row_col_count: 'my_computed_field'
 *                      Reads that Integer/Char field from the PARENT record
 *                      at render time (fully reactive — updates live).
 *                      Use when left column count is computed server-side.
 *
 *   colors         Default background color (hex) for all group headers that
 *                  do not specify their own per-group "color". E.g. "#687da0".
 *
 * ── XML usage examples ────────────────────────────────────────────────────────
 *   <!-- auto-count (recommended) -->
 *   options="{'groups_field':'amount_labels_json'}"
 *
 *   <!-- static number -->
 *   options="{'groups_field':'amount_labels_json', 'row_col_count': 3}"
 *
 *   <!-- field reference -->
 *   options="{'groups_field':'amount_labels_json', 'row_col_count': 'additional_details_row_col_count'}"
 *
 * ── Why <td> instead of <th> ──────────────────────────────────────────────────
 * Odoo's useMagicColumnWidths calls querySelectorAll("thead th") to measure
 * column widths. <th> cells here would offset that map and crush columns to ~20px.
 * <td> cells are invisible to that selector.
 */

// ── All imports at the top (ES module rule) ───────────────────────────────────
/** @odoo-module **/

import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";
import { ListRenderer } from "@web/views/list/list_renderer";
import { registry } from "@web/core/registry";
import { useChildSubEnv, onMounted, onPatched } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";

// ── 1. Patch ListRenderer — ONE patch: getters + width fix ───────────────────

patch(ListRenderer.prototype, {
    get tbipGroupHeaders() {
        const groups = this.env?.__tbipGroupHeaders || [];
        // Groups defined by "columns" are sized from the columns actually
        // rendered, so column_invisible / optional-hidden fields and buttons
        // don't leave a group spanning columns that belong to its neighbour.
        return groups
            .map((g) => (g.columns ? { ...g, span: this.tbipRenderedSpan(g.columns) } : g))
            .filter((g) => g.span > 0);
    },

    /**
     * A null entry in a group's "columns" stands for a button column right
     * after the preceding field; it only counts when that button is rendered.
     */
    tbipRenderedSpan(columns) {
        let span = 0;
        columns.forEach((name, i) => {
            if (!name) return;
            const idx = this.columns.findIndex((c) => c.type === "field" && c.name === name);
            if (idx < 0) return;
            span++;
            let placeholders = 0;
            while (i + 1 + placeholders < columns.length && !columns[i + 1 + placeholders]) {
                placeholders++;
            }
            for (let j = 1; j <= placeholders; j++) {
                const col = this.columns[idx + j];
                if (!col || col.type === "field") break;
                span++;
            }
        });
        return span;
    },
    get tbipGroupRowColCount() {
        // Auto mode: count the columns actually rendered before the first
        // grouped column, so hidden/optional columns and the selector
        // checkbox never shift the group headers out of line.
        const grouped = this.env?.__tbipGroupedColumns;
        if (grouped?.size) {
            const idx = this.columns.findIndex((c) => c.type === "field" && grouped.has(c.name));
            if (idx >= 0) return idx + (this.hasSelectors ? 1 : 0);
        }
        return this.env?.__tbipGroupRowColCount ?? 0;
    },

    setup() {
        super.setup();

        const applyWidthFix = () => {
            const groupHeaders = this.tbipGroupHeaders;
            if (!groupHeaders.length) return;

            const table = this.el?.querySelector?.("table.o_list_table");
            if (!table) return;

            // Remove any previously injected colgroup
            table.querySelector("colgroup.tbip_col_widths")?.remove();

            const ths = Array.from(
                table.querySelectorAll("thead tr:not(.o_tbip_group_header_row) th")
            );
            if (!ths.length) return;

            const leftColCount = this.tbipGroupRowColCount;
            const groupedSpan = groupHeaders.reduce((sum, g) => sum + (g.span || 1), 0);

            // ── Step 1: inject colgroup for grouped columns only ──────────────
            const colgroup = document.createElement("colgroup");
            colgroup.className = "tbip_col_widths";
            ths.forEach((th, index) => {
                const col = document.createElement("col");
                if (index >= leftColCount && index < leftColCount + groupedSpan) {
                    col.style.minWidth = "120px";
                }
                colgroup.appendChild(col);
            });
            table.prepend(colgroup);

            // ── Step 2: switch table to auto layout so min-width is respected ─
            // Must do this AFTER Odoo's useMagicColumnWidths has already run.
            // We use a short timeout to let Odoo finish its width pass first.
            setTimeout(() => {
                if (!table.isConnected) return;

                // Remove hard width from left column <th> elements
                // so they shrink/grow freely and remain draggable
                ths.forEach((th, index) => {
                    if (index < leftColCount) {
                        // Clear Odoo's hard-set width, keep min-width via CSS
                        th.style.removeProperty("width");
                    }
                });

                // Switch to auto layout — lets min-width on <col> actually work
                // and left columns remain resizable
                table.style.tableLayout = "auto";
                table.style.width = "max-content";
                table.style.minWidth = "100%";
            }, 0);
        };

        onMounted(applyWidthFix);
        onPatched(applyWidthFix);
    },
});

// ── 2. Helpers ────────────────────────────────────────────────────────────────

function resolveGroup(grp) {
    if (Array.isArray(grp.columns)) {
        return { label: grp.label ?? "", span: grp.columns.length, columns: grp.columns, color: grp.color || null };
    }
    return { label: grp.label ?? "", span: grp.span ?? 1, color: grp.color || null };
}

function parseGroups(jsonStr) {
    try {
        const raw = JSON.parse(jsonStr);
        if (!Array.isArray(raw)) return null;
        return raw.map(resolveGroup);
    } catch {
        return null;
    }
}

function buildGroupedColSet(rawGroups) {
    const set = new Set();
    if (!Array.isArray(rawGroups)) return set;
    for (const grp of rawGroups) {
        if (Array.isArray(grp.columns)) {
            grp.columns.forEach((c) => c && set.add(c));
        }
    }
    return set;
}

function countLeftColumns(listModel, groupedCols, fallback) {
    const columns = listModel?.columns;
    if (Array.isArray(columns) && columns.length) {
        const visibleNames = columns
            .map((c) => (typeof c === "string" ? c : c.name))
            .filter(Boolean);
        const leftCols = visibleNames.filter((name) => !groupedCols.has(name));
        return leftCols.length > 0 ? leftCols.length : fallback;
    }
    const activeFields = listModel?.activeFields;
    if (activeFields && typeof activeFields === "object") {
        const leftCols = Object.keys(activeFields).filter((f) => !groupedCols.has(f));
        return leftCols.length > 0 ? leftCols.length : fallback;
    }
    return fallback;
}

// ── 3. Field widget ───────────────────────────────────────────────────────────

export class TbipHeaderGroupingWidget extends X2ManyField {
    setup() {
        const opt = this.props.crudOptions || {};
        const staticGroups = (opt.groups || []).map(resolveGroup);
        const rawStaticGroups = opt.groups || [];
        const groupsField = opt.groups_field || null;
        const defaultColor = opt.colors || null;

        const rowColCountOption = opt.row_col_count;
        const parsedAsInt = parseInt(rowColCountOption, 10);
        const rowColCountStatic =
            rowColCountOption === undefined || rowColCountOption === null
                ? null
                : typeof rowColCountOption === "number"
                    ? rowColCountOption
                    : !isNaN(parsedAsInt)
                        ? parsedAsInt
                        : null;

        const rowColCountField =
            rowColCountStatic === null && typeof rowColCountOption === "string"
                ? rowColCountOption
                : null;

        const self = this;

        useChildSubEnv({
            get __tbipGroupHeaders() {
                let groups;
                if (groupsField) {
                    const val = self.props.record?.data?.[groupsField];
                    if (val) {
                        const parsed = parseGroups(val);
                        if (parsed) groups = parsed;
                    }
                }
                if (!groups) groups = staticGroups;
                if (defaultColor) {
                    return groups.map((g) => ({ ...g, color: g.color || defaultColor }));
                }
                return groups;
            },

            // Only exposed in auto mode; an explicit row_col_count wins.
            get __tbipGroupedColumns() {
                if (rowColCountStatic !== null || rowColCountField) return null;
                if (groupsField) {
                    const val = self.props.record?.data?.[groupsField];
                    if (val) {
                        try {
                            const set = buildGroupedColSet(JSON.parse(val));
                            if (set.size) return set;
                        } catch { }
                    }
                }
                return buildGroupedColSet(rawStaticGroups);
            },

            get __tbipGroupRowColCount() {
                if (rowColCountStatic !== null) {
                    return rowColCountStatic;
                }
                if (rowColCountField) {
                    const fieldVal = self.props.record?.data?.[rowColCountField];
                    if (typeof fieldVal === "number" && fieldVal > 0) return fieldVal;
                    const parsed = parseInt(fieldVal, 10);
                    if (!isNaN(parsed) && parsed > 0) return parsed;
                }
                let groupedCols = new Set();
                if (groupsField) {
                    const val = self.props.record?.data?.[groupsField];
                    if (val) {
                        try {
                            const raw = JSON.parse(val);
                            groupedCols = buildGroupedColSet(raw);
                        } catch { }
                    }
                }
                if (groupedCols.size === 0) {
                    groupedCols = buildGroupedColSet(rawStaticGroups);
                }
                return countLeftColumns(self.list, groupedCols, 1);
            },
        });

        super.setup();
    }
}

// ── 4. Register widget ────────────────────────────────────────────────────────

registry.category("fields").add("multi_header_group", {
    ...x2ManyField,
    component: TbipHeaderGroupingWidget,
});