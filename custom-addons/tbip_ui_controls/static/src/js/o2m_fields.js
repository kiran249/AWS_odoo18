/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";

const STYLE_TAG_ID = "tbip-o2m-cell-style";
const COLORABLE_CLASS = "tbip-o2m-colorable";
const SCAN_DEBOUNCE_MS = 150;

patch(WebClient.prototype, {
    async setup() {
        await super.setup();

        const orm = this.env.services.orm;

        try {
            const [bg, border, borderWidth, text, editableOnly] = await Promise.all([
                orm.call("ir.config_parameter", "get_param", ["tbip_ui_controls.o2m_bg_color"]),
                orm.call("ir.config_parameter", "get_param", ["tbip_ui_controls.o2m_border_color"]),
                orm.call("ir.config_parameter", "get_param", ["tbip_ui_controls.o2m_border_width"]),
                orm.call("ir.config_parameter", "get_param", ["tbip_ui_controls.o2m_text_color"]),
                orm.call("ir.config_parameter", "get_param", ["tbip_ui_controls.o2m_editable_only"]),
            ]);

            const bgHex = (bg && bg.trim()) ? bg.trim() : "#ffffff";
            const borderHex = (border && border.trim()) ? border.trim() : "#cccccc";
            const width = borderWidth || "1";
            const textColor = (text && text.trim()) ? text.trim() : "#000000";
            const isEditableOnly = ["true", "1", "yes"].includes(
                String(editableOnly || "").trim().toLowerCase()
            );

            console.log("O2M DEBUG:", { bgHex, borderHex, width, textColor, isEditableOnly });

            this._applyO2mCellStyle({ bgHex, borderHex, width, textColor, isEditableOnly });

            if (isEditableOnly) {
                // Only need to detect "fully readonly" tables when we're
                // restricting color to editable cells. In full-table mode
                // every table gets colored regardless, so no scan needed.
                this._startO2mReadonlyWatcher();
            }

        } catch (e) {
            console.error("O2M Style Error:", e);
        }
    },

    /**
     * Injects a global <style> tag that colors one2many list tables.
     *
     * - If "Highlight Editable Fields Only" is OFF (default / old behavior):
     *   the color is applied to the WHOLE table, every cell, editable or not.
     * - If it is ON: the color is applied ONLY to editable (non-readonly)
     *   cells, AND ONLY on tables that are not entirely readonly/locked
     *   (see _isO2mTableFullyReadonly below). Fully readonly tables are
     *   left completely uncolored, matched via the `.tbip-o2m-colorable`
     *   marker class that the watcher toggles at runtime.
     *
     * Odoo marks a <td> as readonly with the class `o_readonly_modifier`
     * when the field's readonly modifier evaluates to true for that row.
     * Both readonly and editable cells share the class `o_field_cell`.
     */
    _applyO2mCellStyle({ bgHex, borderHex, width, textColor, isEditableOnly }) {
        let styleTag = document.getElementById(STYLE_TAG_ID);
        if (!styleTag) {
            styleTag = document.createElement("style");
            styleTag.id = STYLE_TAG_ID;
            document.head.appendChild(styleTag);
        }

        // NOTE: standard one2many fields get an "o_field_one2many" class on
        // their wrapper div. Custom widgets built on top of the generic
        // x2many base (e.g. multi-header-group, searchable one2many, list
        // banners) only carry "o_field_x2many" instead — they never get
        // "o_field_one2many". We match both so custom-widget one2manys are
        // covered too.
        //
        // IMPORTANT: each full descendant chain must be written out
        // separately for each container class and THEN joined by commas.
        // Writing ".a, .b table td" (grouping only the container part
        // before the comma) is WRONG — a comma starts a brand new,
        // independent selector, so ".a" alone would match the wrapper
        // itself directly, not just its descendant cells. That was the
        // cause of the whole one2many wrapper (search bar included)
        // getting colored as one big bar.
        const cellSuffix = isEditableOnly
            ? "table.o_list_table > tbody > tr > td.o_field_cell:not(.o_readonly_modifier)"
            : "table.o_list_table > tbody > tr > td.o_field_cell";

        const containerClasses = isEditableOnly
            ? [`.o_field_one2many.${COLORABLE_CLASS}`, `.o_field_x2many.${COLORABLE_CLASS}`]
            : [".o_field_one2many", ".o_field_x2many"];

        const cellSelector = containerClasses
            .map((c) => `${c} ${cellSuffix}`)
            .join(", ");

        styleTag.textContent = `
            ${cellSelector} {
                background-color: ${bgHex} !important;
                color: ${textColor} !important;
                border-right: ${width}px solid ${borderHex} !important;
            }
        `;
    },

    /**
     * Determines whether a one2many field's table is entirely readonly/locked
     * (e.g. the whole field turns readonly once a record leaves "draft"),
     * as opposed to a normal editable table where only *some* rows/columns
     * happen to be readonly.
     *
     * Signals checked, in order:
     *   1. PRIMARY: when a field is readonly as a whole, Odoo puts
     *      `o_readonly_modifier` directly on the field's own wrapper div
     *      (the same div that carries `o_field_widget` / `o_field_one2many`),
     *      e.g.:
     *        <div class="o_field_widget o_field_one2many o_readonly_modifier" name="order_line">
     *      This is the most reliable signal and is checked first.
     *   2. If at least one data cell does NOT carry `o_readonly_modifier`,
     *      the table is not fully readonly.
     *   3. If every data cell explicitly carries `o_readonly_modifier`,
     *      the table IS fully readonly.
     *   4. Fallback heuristic if none of the above give a clear answer:
     *      check for the "Add a line" control and row-delete icons —
     *      their absence is a further sign the widget doesn't support
     *      editing right now.
     */
    _isO2mTableFullyReadonly(container) {
        // Signal 1: the field's own wrapper is marked readonly as a whole.
        // For a standard one2many, `container` (matched via .o_field_one2many)
        // IS that wrapper. For custom widgets built on the generic x2many
        // base (multi-header-group, searchable one2many, list banners, etc.)
        // the element carrying "o_field_x2many" is nested INSIDE the real
        // field wrapper, which instead looks like:
        //   <div class="o_field_widget o_field_multi_header_group" name="budget_line_ids">
        // Odoo applies "o_readonly_modifier" on that outer generic wrapper
        // regardless of which widget renders inside it, so we look upward
        // for the nearest element that has both a `name` attribute and the
        // universal `o_field_widget` class to find it reliably.
        const fieldWrapper = container.closest("[name].o_field_widget") || container;
        if (fieldWrapper.classList.contains("o_readonly_modifier")) {
            return true;
        }

        const table = container.querySelector("table.o_list_table");
        if (!table) {
            return true; // nothing rendered yet / no table to color
        }

        const cells = Array.from(
            table.querySelectorAll("tbody > tr > td.o_field_cell")
        );
        if (cells.length === 0) {
            return true; // no data rows to color
        }

        const hasEditableCell = cells.some(
            (td) => !td.classList.contains("o_readonly_modifier")
        );
        if (hasEditableCell) {
            return false; // at least one genuinely editable cell exists
        }

        const allExplicitlyReadonly = cells.every((td) =>
            td.classList.contains("o_readonly_modifier")
        );
        if (allExplicitlyReadonly) {
            return true; // every cell explicitly marked readonly
        }

        // Fallback heuristic: no per-cell readonly/editable markers present
        // at all -> check for editing affordances on the widget itself.
        const hasAddLine = !!container.querySelector(
            ".o_field_x2many_list_row_add"
        );
        const hasDeleteIcon = !!container.querySelector(
            ".o_list_record_remove, .o_list_record_remove_link, .fa-trash-o"
        );
        return !hasAddLine && !hasDeleteIcon;
    },

    /**
     * Scans every one2many field currently in the DOM and toggles the
     * `.tbip-o2m-colorable` marker class based on _isO2mTableFullyReadonly.
     * Only tables carrying this class get colored (see the CSS selector
     * built in _applyO2mCellStyle when isEditableOnly is true).
     */
    _refreshO2mColorableMarkers() {
        document
            .querySelectorAll(".o_field_one2many, .o_field_x2many")
            .forEach((container) => {
                const fullyReadonly = this._isO2mTableFullyReadonly(container);
                container.classList.toggle(COLORABLE_CLASS, !fullyReadonly);
            });
    },

    /**
     * Sets up a debounced MutationObserver so the readonly-detection above
     * stays correct as the user navigates between records, switches a form
     * in/out of edit mode, or opens different one2many tabs — all of which
     * re-render the DOM without a full page reload.
     */
    _startO2mReadonlyWatcher() {
        if (this._o2mObserver) {
            return; // already running
        }

        const scan = () => this._refreshO2mColorableMarkers();

        // Initial pass once the DOM is ready.
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", scan, { once: true });
        } else {
            scan();
        }

        let debounceTimer = null;
        this._o2mObserver = new MutationObserver(() => {
            if (debounceTimer) {
                clearTimeout(debounceTimer);
            }
            debounceTimer = setTimeout(scan, SCAN_DEBOUNCE_MS);
        });

        this._o2mObserver.observe(document.body, {
            childList: true,
            subtree: true,
            attributes: true,
            attributeFilter: ["class"],
        });
    },
});