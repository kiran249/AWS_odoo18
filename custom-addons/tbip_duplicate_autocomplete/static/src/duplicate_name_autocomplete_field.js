/** @odoo-module **/

import { CharField, charField } from "@web/views/fields/char/char_field";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { _t } from "@web/core/l10n/translation";
import { useState, useRef, onWillUnmount } from "@odoo/owl";

/**
 * Generic duplicate-detection autocomplete.
 *
 * Renders a plain input (identical to stock CharField behaviour so record
 * value binding is direct and reliable) with a custom floating dropdown of
 * suggestions. Deliberately does NOT use Odoo's AutoComplete component,
 * because AutoComplete keeps its own internal input state that gets out of
 * sync with the record when the field is unmounted/remounted - e.g. when
 * toggling is_company on res.partner, which swaps between two <field
 * name="name"> renderers sharing the same underlying record field.
 *
 * Fully driven by view-level options - the widget itself has no knowledge
 * of any specific model. Apply it in any form view with:
 *
 *   <field name="name"
 *          widget="duplicate_name_autocomplete"
 *          options="{...}"/>
 */
export class DuplicateNameAutocompleteField extends CharField {
    static template = "tbip_duplicate_autocomplete.DuplicateNameAutocompleteField";
    static props = {
        ...CharField.props,
        options: { type: Object, optional: true },
    };

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = useState({
            suggestions: [],
            showDropdown: false,
        });

        this.inputRef = useRef("input");
        this.debouncedSearch = useDebounced(this._doSearch.bind(this), 250);

        // Prevent any post-unmount state writes.
        this.isUnmounting = false;
        onWillUnmount(() => {
            this.isUnmounting = true;
        });
    }

    // --- Configuration (from view-level options) -------------------------

    get config() {
        const opts = this.props.options || {};
        return {
            model: opts.model || this.props.record.resModel,
            searchField: opts.search_field || this.props.name,
            displayFields: opts.display_fields || ["id", "name"],
            extraDomain: opts.domain || [],
            minChars: opts.min_chars || 2,
            limit: opts.limit || 10,
            onSelect: opts.on_select || "open", // "open" | "fill"
        };
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    // --- Input handling ---------------------------------------------------

    onInput(ev) {
        // Same pattern as stock CharField: write to record on every keystroke.
        // This keeps the record's value in perfect sync with the input,
        // which is what makes the value survive unmount/remount cycles.
        this.props.record.update({ [this.props.name]: ev.target.value });
        this.debouncedSearch(ev.target.value);
    }

    onFocus() {
        // Reopen dropdown if there's a searchable term already in the field.
        const v = this.value;
        if (v && v.length >= this.config.minChars) {
            this._doSearch(v);
        }
    }

    onBlur() {
        // Delay so click-on-suggestion (mousedown) has time to register
        // before blur hides the dropdown.
        setTimeout(() => {
            if (!this.isUnmounting) {
                this.state.showDropdown = false;
            }
        }, 150);
    }

    // --- Search -----------------------------------------------------------

    async _doSearch(term) {
        if (this.isUnmounting) {
            return;
        }
        term = (term || "").trim();
        const cfg = this.config;
        if (term.length < cfg.minChars) {
            this.state.suggestions = [];
            this.state.showDropdown = false;
            return;
        }
        const currentId = this.props.record.resId || 0;
        const domain = [[cfg.searchField, "ilike", term], ...cfg.extraDomain];
        if (currentId) {
            domain.push(["id", "!=", currentId]);
        }
        const fieldsToFetch = Array.from(
            new Set(["id", cfg.searchField, ...cfg.displayFields])
        );
        let records = [];
        try {
            records = await this.orm.searchRead(
                cfg.model,
                domain,
                fieldsToFetch,
                { limit: cfg.limit }
            );
        } catch (e) {
            records = [];
        }
        if (this.isUnmounting) {
            return;
        }
        const extraFields = cfg.displayFields.filter(
            (f) => f !== "id" && f !== cfg.searchField
        );
        this.state.suggestions = records.map((r) => ({
            record: r,
            label: r[cfg.searchField] || r.name || "",
            detail: this._buildDetailString(r, extraFields),
        }));
        this.state.showDropdown = this.state.suggestions.length > 0;
    }

    _buildDetailString(record, fields) {
        const parts = [];
        for (const f of fields) {
            const v = record[f];
            if (v === false || v === null || v === undefined || v === "") {
                continue;
            }
            if (Array.isArray(v) && v.length === 2) {
                parts.push(v[1]);
            } else {
                parts.push(String(v));
            }
        }
        return parts.join(" · ");
    }

    // --- Selection --------------------------------------------------------

    onSelectSuggestion(suggestion, ev) {
        // Use mousedown (not click) so this fires BEFORE input blur.
        ev.preventDefault();
        this.state.showDropdown = false;
        const cfg = this.config;
        if (cfg.onSelect === "fill") {
            this.props.record.update({
                [this.props.name]:
                    suggestion.record[cfg.searchField] ||
                    suggestion.record.name ||
                    "",
            });
            return;
        }
        // Default: open the existing record.
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: cfg.model,
            res_id: suggestion.record.id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

export const duplicateNameAutocompleteField = {
    ...charField,
    component: DuplicateNameAutocompleteField,
    extractProps: (fieldInfo, dynamicInfo) => ({
        ...charField.extractProps(fieldInfo, dynamicInfo),
        options: fieldInfo.options || {},
    }),
    supportedOptions: [
        {
            label: _t("Model"),
            name: "model",
            type: "string",
            help: _t("Model to search. Defaults to the current record's model."),
        },
        {
            label: _t("Search field"),
            name: "search_field",
            type: "string",
            help: _t("Field used for the ilike search. Defaults to the current field."),
        },
        {
            label: _t("Display fields"),
            name: "display_fields",
            type: "array",
            help: _t("Fields to fetch and show in each suggestion row."),
        },
        {
            label: _t("Extra domain"),
            name: "domain",
            type: "array",
            help: _t("Additional domain applied on top of the ilike filter."),
        },
        {
            label: _t("Minimum characters"),
            name: "min_chars",
            type: "number",
        },
        {
            label: _t("Result limit"),
            name: "limit",
            type: "number",
        },
        {
            label: _t("On select"),
            name: "on_select",
            type: "selection",
            choices: [
                { label: _t("Open record"), value: "open" },
                { label: _t("Fill current field"), value: "fill" },
            ],
        },
    ],
};

registry
    .category("fields")
    .add("duplicate_name_autocomplete", duplicateNameAutocompleteField);
