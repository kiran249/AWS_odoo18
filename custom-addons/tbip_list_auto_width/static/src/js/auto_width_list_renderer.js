/** @odoo-module **/

/**
 * tbip_list_auto_width — Odoo 18 compatible auto column width patch
 *
 * Strategy for Odoo 18:
 * - Odoo 18 ListRenderer uses CSS grid (grid-template-columns) for column sizing.
 * - There is NO computeColumnWidthsFromContent() to override.
 * - We patch onMounted and onPatched lifecycle hooks to run our width logic
 *   AFTER the DOM is rendered, measuring real text widths via canvas and
 *   writing back inline styles + updating the grid template.
 */

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { onMounted, onPatched } from "@odoo/owl";

// ─── Canvas-based text measurement (shared singleton) ───────────────────────
const _canvas = document.createElement("canvas");
const _ctx = _canvas.getContext("2d");

function measureText(text, font) {
    _ctx.font = font || "14px sans-serif";
    return _ctx.measureText(String(text || "")).width;
}

function getFont(el) {
    const cs = window.getComputedStyle(el);
    return `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
}

// ─── Core auto-width logic ───────────────────────────────────────────────────
const PADDING = 40;   // px padding per cell (left + right)
const MIN_COL = 80;   // px minimum column width
const MAX_COL = 600;  // px maximum column width (prevent runaway wide cols)

/**
 * Measures and applies auto-widths to a rendered list table.
 * Works on any <table> element — main list views AND embedded o2m/m2m lists.
 *
 * @param {HTMLElement} table  — the <table> DOM element
 */
function applyAutoWidths(table) {
    if (!table || !table.isConnected) return;

    const thead = table.querySelector("thead");
    const tbody = table.querySelector("tbody");
    if (!thead || !tbody) return;

    const headerCells = [...thead.querySelectorAll("tr:first-child th")];
    if (!headerCells.length) return;

    const bodyRows = [...tbody.querySelectorAll("tr")];

    const colWidths = headerCells.map((th, colIdx) => {
        // Skip control/button columns — don't resize them
        if (
            th.classList.contains("o_list_button") ||
            th.classList.contains("o_optional_columns_dropdown") ||
            th.classList.contains("o_list_controller") ||
            th.classList.contains("o_handle_cell") ||
            th.getAttribute("width") === "1"   // Odoo marks fixed-width cols with width="1"
        ) {
            return null; // null = leave this column alone
        }

        const font = getFont(th);

        // Measure header text width
        const headerText = (th.innerText || "").trim();
        let maxWidth = measureText(headerText, font);

        // Measure every cell in this column
        bodyRows.forEach((row) => {
            const cells = row.querySelectorAll("td");
            const td = cells[colIdx];
            if (!td) return;
            if (
                td.classList.contains("o_list_button") ||
                td.classList.contains("o_handle_cell")
            ) return;

            // Try visible text first; fall back to input value (editable rows)
            let text = (td.innerText || "").trim();
            if (!text) {
                const input = td.querySelector("input, textarea, select");
                if (input) {
                    text = (input.value || input.placeholder || "").trim();
                }
            }
            // Also check for badge/tag text
            if (!text) {
                const badge = td.querySelector(".badge, .o_tag");
                if (badge) text = (badge.innerText || "").trim();
            }

            const w = measureText(text, font);
            if (w > maxWidth) maxWidth = w;
        });

        return Math.min(Math.max(Math.ceil(maxWidth + PADDING), MIN_COL), MAX_COL);
    });

    // Apply minWidth only to header cells — let columns grow to fill remaining space
    // Do NOT set hard width/maxWidth so the table stays full width
    headerCells.forEach((th, i) => {
        const w = colWidths[i];
        if (w === null) return;
        th.style.minWidth = w + "px";
    });

    // Apply minWidth to body cells for consistency
    bodyRows.forEach((row) => {
        const cells = [...row.querySelectorAll("td")];
        cells.forEach((td, i) => {
            const w = colWidths[i];
            if (w === null) return;
            td.style.minWidth = w + "px";
        });
    });

    // Keep table full width — only enforce table-layout so minWidths are respected
    table.style.tableLayout = "auto";
    table.style.width = "100%";
}

// ─── Patch ListRenderer lifecycle hooks ─────────────────────────────────────
patch(ListRenderer.prototype, {
    setup() {
        super.setup(...arguments);

        const runWidths = () => {
            const table = this.tableRef?.el;
            if (table) {
                applyAutoWidths(table);
            }

            // Also handle embedded o2m/m2m sub-lists inside this renderer's DOM
            if (table) {
                const subTables = table
                    .closest(".o_form_view, .o_view_controller")
                    ?.querySelectorAll(".o_field_one2many table, .o_field_many2many table") || [];
                subTables.forEach((subTable) => {
                    if (subTable !== table) applyAutoWidths(subTable);
                });
            }
        };

        onMounted(() => {
            // Small defer to let Odoo finish its own column-width pass first
            setTimeout(runWidths, 0);
        });

        onPatched(() => {
            setTimeout(runWidths, 0);
        });
    },
});