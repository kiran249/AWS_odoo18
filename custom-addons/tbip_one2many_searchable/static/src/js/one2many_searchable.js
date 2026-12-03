/** @odoo-module **/
// Copyright (C) Techno Brain Group

import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { useService, useBus } from "@web/core/utils/hooks";
import { SearchModel } from "@web/search/search_model";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";
import { Component, useState, onWillStart, onMounted, onPatched, onWillUnmount, useSubEnv, useRef } from "@odoo/owl";

// ─────────────────────────────────────────────────────────────
// Utility: debounce
// ─────────────────────────────────────────────────────────────
function debounce(fn, delay) {
    let timer = null;
    const wrapper = (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => fn(...args), delay);
    };
    wrapper.cancel = () => clearTimeout(timer);
    return wrapper;
}

// ─────────────────────────────────────────────────────────────
// SearchBarWrapper
// ─────────────────────────────────────────────────────────────
class SearchBarWrapper extends Component {
    static template = "tbip_one2many_searchable.SearchBarWrapper";
    static components = { SearchBar };
    static props = {
        resModel: { type: String },
        searchViewArch: { type: String },
        searchViewId: { type: [Number, Boolean] },
        searchViewFields: { type: Object },
        irFilters: { type: Array, optional: true },
        context: { type: Object, optional: true },
        defaultGroupBy: { type: String, optional: true },
        defaultFilter: { type: String, optional: true },
        onSearchUpdate: { type: Function },
        onSearchModelReady: { type: Function, optional: true },
    };

    setup() {
        const orm = useService("orm");
        const view = useService("view");
        const dialog = useService("dialog");
        let field = null;
        let name = null;
        try {
            field = useService("field");
        } catch (e) { /* optional */
        }
        try {
            name = useService("name");
        } catch (e) { /* optional */
        }

        const services = { field, name, orm, view, dialog };

        const parentActionId = this.env.config?.actionId || false;

        // Build context with search_default_ keys for defaults
        const searchContext = { ...(this.props.context || {}) };
        if (this.props.defaultGroupBy) {
            searchContext[`search_default_${this.props.defaultGroupBy}`] = 1;
        }
        if (this.props.defaultFilter) {
            searchContext[`search_default_${this.props.defaultFilter}`] = 1;
        }

        const irFilters = this.props.irFilters || [];
        const hasDefaultFavorite = irFilters.some((f) => f.is_default);

        const config = {
            resModel: this.props.resModel,
            searchViewArch: this.props.searchViewArch,
            searchViewId: this.props.searchViewId,
            searchViewFields: this.props.searchViewFields,
            irFilters,
            loadIrFilters: false,
            context: searchContext,
            domain: [],
            groupBy: [],
            orderBy: [],
            display: { searchPanel: false },
            activateFavorite: hasDefaultFavorite,
        };

        this.searchModel = new SearchModel(this.env, services);

        useSubEnv({
            searchModel: this.searchModel,
            config: {
                viewSwitcherEntries: [],
                viewType: "list",
                breadcrumbs: [],
                pagerProps: null,
                embeddedActions: [],
                disableSearchBarAutofocus: true,
                getDisplayName: () => this.props.resModel,
                actionId: parentActionId,
                actionType: "ir.actions.act_window",
            },
        });

        // Bus handles user-initiated search changes (typing, clicking filters)
        useBus(this.searchModel, "update", () => {
            this.props.onSearchUpdate(this.searchModel);
        });

        onWillStart(async () => {
            await this.searchModel.load(config);
            // After load, notify parent about the searchModel reference.
            if (this.props.onSearchModelReady) {
                this.props.onSearchModelReady(this.searchModel);
            }
            // Trigger an update so the parent's search handler runs with the
            // fully-loaded state (including any default filters / groupBy that
            // were applied during load). Critical on duplicated tabs where the
            // usual URL/action init sequence doesn't fire.
            this.props.onSearchUpdate(this.searchModel);
        });
    }
}

// ─────────────────────────────────────────────────────────────
// Register SearchBarWrapper as a component available inside
// X2ManyField's template (so the inherited template can use it).
// ─────────────────────────────────────────────────────────────
function _injectSearchBarWrapper(Component) {
    if (!Component) return;
    if (Component.components?.SearchBarWrapper) return;  // already patched
    Component.components = {
        ...(Component.components || {}),
        SearchBarWrapper,
    };
}

// 1. Patch the base X2ManyField
_injectSearchBarWrapper(X2ManyField);

// 2. Patch every currently-registered x2many-derived component
const _fieldsRegistry = registry.category("fields");
for (const value of _fieldsRegistry.getAll()) {
    const Comp = value?.component;
    if (Comp && (Comp === X2ManyField || Comp.prototype instanceof X2ManyField)) {
        _injectSearchBarWrapper(Comp);
    }
}

// 3. Catch any x2many components registered AFTER our module loads
if (_fieldsRegistry.addEventListener) {
    _fieldsRegistry.addEventListener("UPDATE", (ev) => {
        const value = ev.detail?.value;
        const Comp = value?.component;
        if (Comp && (Comp === X2ManyField || Comp.prototype instanceof X2ManyField)) {
            _injectSearchBarWrapper(Comp);
        }
    });
}

// ─────────────────────────────────────────────────────────────
// Patch X2ManyField.prototype
//
// This automatically applies to every component that extends
// X2ManyField: the default one2many, sol_o2m,
// account_move_line_one2many, purchase_order_line_x2many, and
// any custom subclass anywhere in Odoo.
//
// Options (passed via field's options attribute):
//   options="{'default_group_by': 'group_parent'}"
//   options="{'default_filter': 'auto_sum'}"
// ─────────────────────────────────────────────────────────────
patch(X2ManyField.prototype, {
    setup() {
        super.setup();

        // OWL hooks must always be called unconditionally — call them first,
        // then we gate the actual search work by view mode.
        this.viewService = useService("view");
        this.orm = useService("orm");
        this.rootRef = useRef("rootRef");

        this.searchState = useState({ ready: false });
        this.searchViewArch = null;
        this.searchViewId = false;
        this.searchViewFields = {};
        this.irFilters = [];

        this._isFiltered = false;
        this._isGrouped = false;
        this._searchModelRef = null;
        this._initialApplyDone = false;
        this._searchInFlight = false;
        this._mountTimer = null;
        this._lastRowSignature = "";
        this._rowTagCounter = 0;

        this._debouncedSearch = debounce(
            (searchModel) => this._doSearchUpdate(searchModel),
            250
        );

        this._reapplyOnPatch = debounce(() => {
            if (!this._searchEnabled) return;
            if (this._searchInFlight) return;
            if (!this._searchModelRef) return;
            const sm = this._searchModelRef;
            const hasSearchState =
                (sm.domain?.length > 0) || (sm.groupBy?.length > 0);
            if (!hasSearchState) return;
            const el = this._getWidgetEl();
            if (!el) return;
            // Skip while a row is being inline-edited — don't yank focus
            if (el.querySelector(".o_selected_row")) return;
            // Skip while any o2m record is opened in a side form pane / sub-view —
            // rebuilding the tbody would tear the row out from under the pane and
            // Odoo would interpret it as "record gone" and close the pane.
            const list = this.props.record.data[this.props.name];
            if (list && list.editedRecord) return;
            // Skip if data rows haven't rendered yet — nothing to group / filter.
            const dataRows = el.querySelectorAll(".o_data_row");
            if (dataRows.length === 0) return;

            // If Odoo re-rendered the row set since we last decorated, our old
            // idToRow map (and any group decorations still in the DOM) point at
            // dead nodes. Detect this by comparing the current row-order
            // signature to the one captured at our last successful apply.
            const currentSig = this._computeRowSignature(dataRows);
            const staleDecorations =
                currentSig !== this._lastRowSignature;

            const domHasGroups = !!el.querySelector(".o2m_group_header");
            const wantsGroups = sm.groupBy?.length > 0;
            const groupStateMismatch = wantsGroups && !domHasGroups;

            // If nothing changed (rows same, groups still present as expected),
            // skip — avoids re-render loops.
            if (this._initialApplyDone && !staleDecorations && !groupStateMismatch) {
                return;
            }

            // Rows are ready now — mark initial done if it wasn't already,
            // and (re)apply the search state against the current DOM.
            if (!this._initialApplyDone) {
                this._initialApplyDone = true;
                this._showListBody();
            }
            this._doSearchUpdate(sm);
        }, 80);
        // Only enable the search bar for list rendering.
        // Kanban mode is incompatible — our DOM manipulation targets <tbody>/<tr>.
        const activeField = this.props.record.activeFields?.[this.props.name];
        const viewMode = this.props.viewMode || activeField?.viewMode || "list";
        this._searchEnabled = viewMode === "list";

        onWillStart(async () => {
            if (!this._searchEnabled) return;
            await this._loadSearchView();
            this.searchState.ready = true;
        });

        onMounted(() => {
            if (!this._searchEnabled) return;
            this._scheduleInitialApply();
            // Pin horizontal scroll while inline-editing — suppresses Odoo's
            // focus-driven auto-scroll-to-leftmost-cell between row hops.
            const el = this._getWidgetEl();
            if (!el) return;
            const sc = this._findScrollableAncestor(el.querySelector("tbody"));
            if (!sc) return;
            this._pinnedScrollLeft = null;
            this._userScrollActive = false;

            const onScroll = () => {
                // Don't fight the user while they're actively dragging the scrollbar.
                // Scrollbar drags only emit `scroll` events (not wheel/touchstart),
                // so without this guard the pin snaps scrollLeft back on every drag.
                if (this._userScrollActive) return;
                if (this._pinnedScrollLeft != null &&
                    Math.abs(sc.scrollLeft - this._pinnedScrollLeft) > 4) {
                    sc.scrollLeft = this._pinnedScrollLeft;
                }
            };
            const onWheelOrDrag = () => { this._pinnedScrollLeft = sc.scrollLeft; };

            // Pointer events on the scroll host itself = scrollbar interaction
            // (rows/cells are children, so they don't bubble up with target === sc).
            const onPointerDown = (ev) => {
                if (ev.target === sc) {
                    this._userScrollActive = true;
                }
            };
            const onPointerUp = () => {
                if (!this._userScrollActive) return;
                this._userScrollActive = false;
                this._pinnedScrollLeft = sc.scrollLeft;
            };

            sc.addEventListener("scroll", onScroll, { passive: true });
            sc.addEventListener("wheel", onWheelOrDrag, { passive: true, capture: true });
            sc.addEventListener("touchstart", onWheelOrDrag, { passive: true, capture: true });
            sc.addEventListener("pointerdown", onPointerDown, { passive: true });
            window.addEventListener("pointerup", onPointerUp, { passive: true });

            el.addEventListener("focusin", (ev) => {
                if (ev.target.closest("td")) {
                    this._pinnedScrollLeft = sc.scrollLeft;
                }
            });
            el.addEventListener("focusout", () => {
                setTimeout(() => {
                    if (!el.contains(document.activeElement)) {
                        this._pinnedScrollLeft = null;
                    }
                }, 80);
            });
        });

        onPatched(() => {
            this._reapplyOnPatch();
        });
        onWillUnmount(() => {
            this._debouncedSearch.cancel();
            this._reapplyOnPatch.cancel();
            clearTimeout(this._mountTimer);
        });
    },

    // ── Computed getters ──────────────────────────────────────

    get comodelName() {
        return this.props.record.fields[this.props.name].relation;
    },

    get widgetOptions() {
        if (this.props.attrs?.options) {
            const opts = this.props.attrs.options;
            if (typeof opts === "string") {
                try {
                    return JSON.parse(opts.replace(/'/g, '"'));
                } catch {
                    return {};
                }
            }
            return opts;
        }
        return this.props.record.activeFields?.[this.props.name]?.options || {};
    },

    get defaultGroupBy() {
        return this.widgetOptions.default_group_by || "";
    },

    get defaultFilter() {
        return this.widgetOptions.default_filter || "";
    },

    // ── DOM scoping ──────────────────────────────────────────

    _getWidgetEl() {
        if (this.rootRef.el) {
            return this.rootRef.el.closest(".o_field_one2many_searchable")
                || this.rootRef.el.closest(".o_field_x2many")
                || this.rootRef.el;
        }
        if (this.__owl__?.bdom?.el) {
            const el = this.__owl__.bdom.el;
            return el.closest?.(".o_field_one2many_searchable")
                || el.closest?.(".o_field_x2many")
                || el;
        }
        return null;
    },

    // ── SearchModel reference callback ───────────────────────
    // Called by SearchBarWrapper after searchModel.load() completes.

    onSearchModelReady(searchModel) {
        this._searchModelRef = searchModel;

        const domain = searchModel.domain || [];
        const groupBy = searchModel.groupBy || [];
        const hasInitialSearch = domain.length > 0 || groupBy.length > 0;

        // If there's a default filter/groupBy, hide the list body immediately
        // to prevent the "flash of unfiltered content" while we wait for rows
        // to render and our filter/groupBy to apply.
        if (hasInitialSearch) {
            this._hideListBody();
        }

        if (!this._initialApplyDone) {
            this._scheduleInitialApply();
        }
    },

    /**
     * Hide the O2M list tbody to prevent flash of all rows before
     * the default filter/groupBy is applied.
     */
    _hideListBody() {
        const el = this._getWidgetEl();
        if (!el) return;
        el.classList.add("o2m_search_loading");
    },

    /**
     * Reveal the O2M list tbody after the initial filter/groupBy is applied.
     */
    _showListBody() {
        const el = this._getWidgetEl();
        if (!el) return;
        el.classList.remove("o2m_search_loading");
    },

    /**
     * Schedule the initial apply of default filters/groupBy.
     * Uses increasing delays to wait for the O2M list rows to render, and
     * for the search model to finish replaying default filters on tab
     * duplication.
     */
    _scheduleInitialApply(attempt = 0) {
        if (this._initialApplyDone) return;
        if (!this._searchModelRef) return;

        const sm = this._searchModelRef;
        const domain = sm.domain || [];
        const groupBy = sm.groupBy || [];

        // Detect pending defaults that haven't been applied to the search model
        // yet. This happens on duplicated tabs: OWL re-runs setup faster than
        // the search model finishes replaying `search_default_*` context keys
        // and any active ir.filter's group_by/domain.
        const ctx = sm.context || {};
        const hasPendingDefaults =
            Object.keys(ctx).some((k) => k.startsWith("search_default_")) ||
            (sm.irFilters || []).some((f) => f.is_default);

        if (domain.length === 0 && groupBy.length === 0 && !hasPendingDefaults) {
            this._initialApplyDone = true;
            this._showListBody();
            return;
        }

        const MAX_ATTEMPTS = 15;
        const DELAY = 100;

        clearTimeout(this._mountTimer);
        this._mountTimer = setTimeout(async () => {
            const el = this._getWidgetEl();
            const rowCount = el ? el.querySelectorAll(".o_data_row").length : 0;

            // Wait for BOTH: rows to be rendered AND search model to have
            // settled (defaults applied). On duplicated tabs one arrives
            // before the other.
            const smNow = this._searchModelRef;
            const smReady =
                (smNow.domain?.length > 0) ||
                (smNow.groupBy?.length > 0) ||
                !Object.keys(smNow.context || {}).some((k) => k.startsWith("search_default_"));

            if (rowCount > 0 && smReady) {
                this._initialApplyDone = true;
                await this._doSearchUpdate(smNow);
                this._showListBody();
            } else if (attempt < MAX_ATTEMPTS) {
                this._scheduleInitialApply(attempt + 1);
            } else {
                // Give up gracefully — apply whatever we have.
                this._initialApplyDone = true;
                if (smNow.domain?.length > 0 || smNow.groupBy?.length > 0) {
                    await this._doSearchUpdate(smNow);
                }
                this._showListBody();
            }
        }, DELAY);
    },

    // ── Data loading ─────────────────────────────────────────

    async _loadSearchView() {
        try {
            const result = await this.viewService.loadViews(
                {
                    resModel: this.comodelName,
                    views: [[false, "search"]],
                    context: this.props.record.context || {},
                },
                { loadIrFilters: true }
            );

            const searchView = result.views.search;
            this.searchViewArch = searchView?.arch || "<search/>";
            this.searchViewId = searchView?.id ?? false;
            this.searchViewFields = result.fields || searchView?.fields || {};

            try {
                const parentActionId = this.env.config?.actionId || false;
                this.irFilters = await this.orm.call(
                    "ir.filters", "get_filters",
                    [this.comodelName, parentActionId],
                );
            } catch {
                this.irFilters = [];
            }
        } catch (error) {
            console.warn("[one2many_searchable] Failed to load search view:", error);
            this.searchViewArch = "<search/>";
            this.searchViewId = false;
            this.searchViewFields = {};
            this.irFilters = [];
        }
    },

    // ── Search handling ──────────────────────────────────────

    /**
     * Called by SearchBarWrapper bus on user-initiated search changes.
     */
    onSearchUpdate(searchModel) {
        if (!searchModel) return;
        this._debouncedSearch(searchModel);
    },

    /**
     * Core search/groupBy execution — called both by debounced user
     * updates and by the initial apply on mount.
     */
    async _doSearchUpdate(searchModel) {
        this._searchInFlight = true;
        try {
            const searchDomain = searchModel.domain || [];
            const searchGroupBy = searchModel.groupBy || [];

            // Snapshot which groups are currently expanded BEFORE _restoreAllRecords
            // removes them. _renderNestedGroups will consume this to restore the
            // expansion state after rebuilding (so saving a record doesn't fold
            // every group back up).
            const _el = this._getWidgetEl();
            this._pendingExpandedKeys = new Set();
            if (_el) {
                _el.querySelectorAll(".o2m_group_header").forEach((h) => {
                    const caret = h.querySelector(".o2m_group_caret");
                    if (caret && caret.textContent.trim() === "▼") {
                        this._pendingExpandedKeys.add(
                            `${h.dataset.depth}|${h.dataset.groupKey || ""}`
                        );
                    }
                });
            }

            // Always restore to clean state first
            this._restoreAllRecords();

            if (searchDomain.length === 0 && searchGroupBy.length === 0) {
                return;
            }

            const list = this.props.record.data[this.props.name];
            if (!list) return;

            const allIds = (list.currentIds || list.resIds || [])
                .filter((id) => typeof id === "number");
            if (allIds.length === 0) return;

            const allIdSet = new Set(allIds);
            const baseDomain = [["id", "in", allIds]];
            const fullDomain = [...baseDomain, ...searchDomain];

            try {
                if (searchDomain.length > 0) {
                    const matchingIds = await this.orm.search(
                        this.comodelName,
                        fullDomain,
                        { limit: false, context: this._searchExtraContext() }
                    );
                    const matchingSet = new Set(matchingIds);
                    this._isFiltered = true;
                    this._applyVisualFilter(matchingSet, allIds);
                }

                if (searchGroupBy.length > 0) {
                    const groupDomain = searchDomain.length > 0 ? fullDomain : baseDomain;
                    await this._applyGroupBy(groupDomain, searchGroupBy, allIds, allIdSet);
                }
            } catch (error) {
                console.error("[one2many_searchable] Search update error:", error);
            }
        } finally {
            this._searchInFlight = false;
        }
    },

    // ── Group By ─────────────────────────────────────────────

    async _applyGroupBy(domain, groupByFields, allIds, allIdSet) {
        const numericFields = this._getNumericFields();
        const groupTree = await this._buildGroupTree(
            domain, groupByFields, 0, allIdSet, numericFields
        );
        this._renderNestedGroups(groupTree, allIds);
    },

    /**
     * Extra context injected into readGroup / search calls so that server-side
     * _search overrides on referenced comodels don't strip records the user
     * legitimately needs to see. Currently:
     *   - show_parent_account: unlocks view accounts for account.account
     *     (see tbip_account_parent._search override) — without it, Group-By
     *     on any account.account Many2one fails with a spurious AccessError
     *     when any group's account_id is a view/parent account.
     * Add other keys here if new comodel overrides create the same issue.
     */
    _searchExtraContext() {
        const base = this.props.record?.context || {};
        return {
            ...base,
            show_parent_account: true,
        };
    },

    _getNumericFields() {
        const numericTypes = new Set(["float", "integer", "monetary"]);
        const result = {};
        for (const [fname, fdef] of Object.entries(this.searchViewFields || {})) {
            if (numericTypes.has(fdef.type)) {
                result[fname] = fdef;
            }
        }
        return result;
    },

    async _buildGroupTree(domain, groupByFields, depth, allIdSet, numericFields) {
        if (depth >= groupByFields.length) return null;

        const groupBySpec = groupByFields[depth];
        const baseField = groupBySpec.includes(":") ? groupBySpec.split(":")[0] : groupBySpec;

        const readFields = [baseField];
        for (const fname of Object.keys(numericFields)) {
            if (fname !== baseField && !readFields.includes(fname)) {
                readFields.push(fname);
            }
        }

        const extraCtx = this._searchExtraContext();

        const groups = await this.orm.readGroup(
            this.comodelName, domain, readFields, [groupBySpec],
            { context: extraCtx },
        );

        if (groups.length === 0) return [];

        // Parallel ID resolution for all groups at this depth
        const idPromises = groups.map((group) =>
            this.orm.search(this.comodelName, group.__domain || [], { limit: false, context: extraCtx })
        );
        const groupIdArrays = await Promise.all(idPromises);

        const result = [];
        const childPromises = [];

        for (let i = 0; i < groups.length; i++) {
            const group = groups[i];
            const groupIds = groupIdArrays[i];
            const filteredIds = groupIds.filter((id) => allIdSet.has(id));
            if (filteredIds.length === 0) continue;

            let label = group[groupBySpec] || group[baseField];
            if (Array.isArray(label)) label = label[1];
            if (label === false || label == null) label = "Undefined";

            const aggregates = {};
            for (const [fname, fdef] of Object.entries(numericFields)) {
                if (fname in group && fname !== baseField) {
                    aggregates[fname] = {
                        value: group[fname] || 0,
                        string: fdef.string || fname,
                    };
                }
            }

            const filteredIdSet = new Set(filteredIds);
            const node = {
                label: String(label),
                count: filteredIds.length,
                ids: filteredIdSet,
                depth,
                children: null,
                aggregates,
            };

            result.push(node);

            if (depth + 1 < groupByFields.length) {
                childPromises.push(
                    this._buildGroupTree(
                        group.__domain || [],
                        groupByFields,
                        depth + 1,
                        filteredIdSet,
                        numericFields
                    ).then((children) => {
                        node.children = children;
                    })
                );
            }
        }

        if (childPromises.length > 0) {
            await Promise.all(childPromises);
        }

        return result;
    },

    // ── DOM Rendering ────────────────────────────────────────

    _buildIdToRowMap(rows, allIds) {
        const idToRow = new Map();
        const list = this.props.record.data[this.props.name];
        const records = list?.records || [];

        // Odoo 18: <tr class="o_data_row"> carries data-id = the record's
        // DataPoint id (record.id), a STRING like "...__list__..._7" — NOT the
        // numeric resId. Build a datapoint-id -> resId lookup from list.records,
        // then map each DOM row by its own data-id. This is ORDER-INDEPENDENT:
        // it does not matter whether list.records and the DOM rows are in the
        // same order, or whether stale group headers changed the row count —
        // which is exactly what broke index/position-based pairing on nested
        // group-by.
        const dpIdToResId = new Map();
        for (const rec of records) {
            if (rec && rec.id != null && typeof rec.resId === "number") {
                dpIdToResId.set(String(rec.id), rec.resId);
            }
        }

        const dataRows = rows.filter((r) => r.classList.contains("o_data_row"));

        let mappedByDataId = 0;
        for (const row of dataRows) {
            const dpId = row.dataset.id;
            if (dpId && dpIdToResId.has(dpId)) {
                idToRow.set(dpIdToResId.get(dpId), row);
                mappedByDataId++;
            }
        }

        // If every data row resolved via data-id, we're done — this is the
        // reliable path.
        if (mappedByDataId === dataRows.length && mappedByDataId > 0) {
            return idToRow;
        }

        // ---- Fallbacks (only if data-id lookup was incomplete) ----
        idToRow.clear();

        // Positional against list.records (DOM order usually matches here).
        if (records.length === dataRows.length && records.length > 0) {
            let ok = true;
            for (let i = 0; i < dataRows.length; i++) {
                const resId = records[i].resId;
                if (typeof resId !== "number") { ok = false; break; }
                idToRow.set(resId, dataRows[i]);
            }
            if (ok) return idToRow;
            idToRow.clear();
        }

        // Last resort: positional against allIds.
        dataRows.forEach((row, index) => {
            if (index < allIds.length) idToRow.set(allIds[index], row);
        });
        return idToRow;
    },

    _renderNestedGroups(groupTree, allIds) {
        const el = this._getWidgetEl();
        if (!el) return;

        const tbody = el.querySelector("tbody.o_list_values, tbody");
        if (!tbody) return;

        // Remove any stale group headers from a previous grouping level FIRST,
        // so row/record counts line up when we build the id->row map below.
        tbody.querySelectorAll(".o2m_group_header").forEach((h) => h.remove());

        const rows = Array.from(tbody.querySelectorAll(":scope > .o_data_row"));
        if (rows.length === 0) return;

        // Preserve scroll position of the table's scrollable ancestor. Removing
        // every <tr> from tbody briefly collapses scrollWidth to viewport size,
        // and the browser clamps scrollLeft to 0 — the user visibly snaps back
        // to column 0 after every save (the "slide left" issue). We capture
        // here and restore after tbody.appendChild(fragment) below.
        const scrollContainer = this._findScrollableAncestor(tbody);
        const savedScrollLeft = scrollContainer ? scrollContainer.scrollLeft : 0;
        const savedScrollTop = scrollContainer ? scrollContainer.scrollTop : 0;

        // Read the expansion snapshot captured by _doSearchUpdate (before
        // _restoreAllRecords removed the old headers).
        const expandedKeys = this._pendingExpandedKeys || new Set();
        this._pendingExpandedKeys = null;

        const nonDataRows = Array.from(
            tbody.querySelectorAll(":scope > tr:not(.o_data_row):not(.o2m_group_header)")
        );

        const colCount = rows[0]?.querySelectorAll("td").length || 1;

        const columnFieldMap = {};
        const thead = el.querySelector("thead");
        if (thead) {
            thead.querySelectorAll("th").forEach((th, i) => {
                if (th.dataset.name) columnFieldMap[i] = th.dataset.name;
            });
        }

        const idToRow = this._buildIdToRowMap(rows, allIds);

        rows.forEach((row) => row.remove());
        nonDataRows.forEach((row) => row.remove());

        const fragment = document.createDocumentFragment();

        if (groupTree?.length > 0) {
            this._insertGroupNodes(fragment, groupTree, idToRow, allIds, colCount, columnFieldMap);
        }

        const usedIds = this._collectAllIds(groupTree);
        for (const [id, row] of idToRow) {
            if (!usedIds.has(id)) {
                fragment.appendChild(row);
            }
        }

        for (const row of nonDataRows) {
            fragment.appendChild(row);
        }

        tbody.appendChild(fragment);

        // Restore scroll position before paint so the user never sees the snap
        // back to column 0.
        if (scrollContainer) {
            scrollContainer.scrollLeft = savedScrollLeft;
            scrollContainer.scrollTop = savedScrollTop;
        }

        // Re-expand the groups that were open before the rebuild
        if (expandedKeys.size > 0) {
            tbody.querySelectorAll(".o2m_group_header").forEach((h) => {
                const key = `${h.dataset.depth}|${h.dataset.groupKey || ""}`;
                if (expandedKeys.has(key)) {
                    h.click();
                }
            });
        }

        // Re-clicking headers triggers the expand/collapse handler which can
        // also nudge layout — restore again as a safety net.
        if (scrollContainer) {
            scrollContainer.scrollLeft = savedScrollLeft;
            scrollContainer.scrollTop = savedScrollTop;
        }

        // Snapshot the current row-order signature so _reapplyOnPatch can tell
        // whether Odoo has since re-rendered rows out from under our
        // decorations — in which case we must rebuild the idToRow map.
        const finalRows = tbody.querySelectorAll(":scope > .o_data_row");
        this._lastRowSignature = this._computeRowSignature(finalRows);

        this._isGrouped = true;
    },

    _insertGroupNodes(container, nodes, idToRow, allIds, colCount, columnFieldMap) {
        if (!nodes) return;

        for (const node of nodes) {
            const indent = node.depth * 20;
            const bgColors = [
                "var(--o-list-group-header-bg, #e9ecef)",
                "var(--o-list-group-header-bg-2, #f0f0f0)",
                "var(--o-list-group-header-bg-3, #f8f8f8)",
            ];
            const bgColor = bgColors[Math.min(node.depth, bgColors.length - 1)];

            const aggregateColumns = {};
            if (node.aggregates) {
                for (const [fname, agg] of Object.entries(node.aggregates)) {
                    for (const [colIdx, colField] of Object.entries(columnFieldMap)) {
                        if (colField === fname) {
                            aggregateColumns[parseInt(colIdx)] = agg;
                            break;
                        }
                    }
                }
            }

            const aggIndices = Object.keys(aggregateColumns).map(Number).sort((a, b) => a - b);

            const headerRow = document.createElement("tr");
            headerRow.className = "o2m_group_header";
            headerRow.dataset.depth = node.depth;
            headerRow.dataset.groupKey = node.label;
            headerRow.style.cssText = `background-color:${bgColor};cursor:pointer;font-weight:bold;`;

            if (aggIndices.length > 0) {
                const firstAggCol = aggIndices[0];
                const labelTd = document.createElement("td");
                labelTd.colSpan = firstAggCol;
                labelTd.style.cssText = `padding:8px 12px;padding-left:${12 + indent}px;`;
                labelTd.innerHTML = `<span class="o2m_group_caret" style="margin-right:6px;">▶</span>${this._escapeHtml(node.label)}<span style="margin-left:8px;opacity:.6;">(${node.count})</span>`;
                headerRow.appendChild(labelTd);

                for (let i = firstAggCol; i < colCount; i++) {
                    const td = document.createElement("td");
                    td.style.padding = "8px 4px";
                    if (aggregateColumns[i]) {
                        const val = aggregateColumns[i].value;
                        td.style.fontWeight = "bold";
                        td.style.textAlign = "right";
                        td.textContent = typeof val === "number"
                            ? val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
                            : String(val);
                    }
                    headerRow.appendChild(td);
                }
            } else {
                const td = document.createElement("td");
                td.colSpan = colCount;
                td.style.cssText = `padding:8px 12px;padding-left:${12 + indent}px;`;
                td.innerHTML = `<span class="o2m_group_caret" style="margin-right:6px;">▶</span>${this._escapeHtml(node.label)}<span style="margin-left:8px;opacity:.6;">(${node.count})</span>`;
                headerRow.appendChild(td);
            }

            container.appendChild(headerRow);

            // directChildren = ONLY the next-level rows this header directly controls.
            // - If this group has sub-groups: directChildren = the immediate child group headers.
            // - If this group is a leaf: directChildren = the data rows for this group.
            // allDescendants = every row beneath this header (used to fold the entire subtree
            // back up when the user collapses this header).
            const directChildren = [];
            const allDescendants = [];

            if (node.children?.length > 0) {
                for (const childNode of node.children) {
                    const beforeCount = container.childNodes.length;
                    this._insertGroupNodes(container, [childNode], idToRow, allIds, colCount, columnFieldMap);
                    const afterCount = container.childNodes.length;

                    if (afterCount > beforeCount) {
                        const childHeader = container.childNodes[beforeCount];
                        directChildren.push(childHeader);
                    }
                    for (let i = beforeCount; i < afterCount; i++) {
                        allDescendants.push(container.childNodes[i]);
                    }
                }
            } else {
                for (const recordId of allIds) {
                    if (node.ids.has(recordId)) {
                        const row = idToRow.get(recordId);
                        if (row) {
                            row.style.display = "";
                            container.appendChild(row);
                            directChildren.push(row);
                            allDescendants.push(row);
                        }
                    }
                }
            }

            // Start folded
            for (const el of allDescendants) {
                el.style.display = "none";
            }

            headerRow.addEventListener("click", (ev) => {
                ev.stopPropagation();
                const caret = headerRow.querySelector(".o2m_group_caret");
                const isCollapsed = caret.textContent.trim() === "▶";
                caret.textContent = isCollapsed ? "▼" : "▶";

                if (isCollapsed) {
                    for (const el of directChildren) {
                        el.style.display = "";
                    }
                } else {
                    for (const el of allDescendants) {
                        el.style.display = "none";
                    }
                    for (const el of allDescendants) {
                        if (el.classList?.contains("o2m_group_header")) {
                            const nestedCaret = el.querySelector(".o2m_group_caret");
                            if (nestedCaret) nestedCaret.textContent = "▶";
                        }
                    }
                }
            }, { passive: true });
        }
    },

    // ── Visual filter / restore ──────────────────────────────

    _applyVisualFilter(matchingSet, allIds) {
        const el = this._getWidgetEl();
        if (!el) return;
        const list = this.props.record.data[this.props.name];
        const records = list?.records || [];
        const rows = Array.from(el.querySelectorAll(":scope .o_data_row"));

        // Order-independent: resolve each row's resId by its data-id (record.id).
        const dpIdToResId = new Map();
        for (const rec of records) {
            if (rec && rec.id != null && typeof rec.resId === "number") {
                dpIdToResId.set(String(rec.id), rec.resId);
            }
        }

        let allResolved = rows.length > 0;
        for (const row of rows) {
            const dpId = row.dataset.id;
            if (dpId && dpIdToResId.has(dpId)) {
                const resId = dpIdToResId.get(dpId);
                row.style.display = matchingSet.has(resId) ? "" : "none";
            } else {
                allResolved = false;
            }
        }
        if (allResolved) return;

        // Fallback: positional against allIds.
        rows.forEach((row, index) => {
            if (index < allIds.length) {
                row.style.display = matchingSet.has(allIds[index]) ? "" : "none";
            }
        });
    },

    _restoreAllRecords() {
        this._isFiltered = false;
        this._isGrouped = false;
        const el = this._getWidgetEl();
        if (!el) return;
        el.querySelectorAll(".o2m_group_header").forEach((h) => h.remove());
        el.querySelectorAll(".o_data_row").forEach((row) => {
            row.style.display = "";
        });
    },

    // ── Helpers ───────────────────────────────────────────────

    /**
     * Cheap fingerprint of the current DOM row-set: identity + order.
     * Used by _reapplyOnPatch to detect when Odoo has re-rendered rows
     * out from under our group-header decorations, so we know to rebuild
     * the idToRow map and reapply. Falls back to per-row DOM identity
     * (via a weakly-tracked counter) when data-id isn't populated yet.
     */
    _computeRowSignature(rows) {
        if (!rows || rows.length === 0) return "";
        const parts = [];
        for (const row of rows) {
            const dataId = row.dataset.id;
            if (dataId) {
                parts.push(dataId);
            } else {
                // Tag the node so identity persists across signature calls
                // even without a data-id.
                if (!row.__o2mSearchTag) {
                    row.__o2mSearchTag = `n${++this._rowTagCounter}`;
                }
                parts.push(row.__o2mSearchTag);
            }
        }
        return parts.join("|");
    },

    _collectAllIds(nodes) {
        const ids = new Set();
        if (!nodes) return ids;
        for (const node of nodes) {
            for (const id of node.ids) ids.add(id);
            if (node.children) {
                for (const id of this._collectAllIds(node.children)) ids.add(id);
            }
        }
        return ids;
    },

    _escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str;
        return div.innerHTML;
    },

    _findScrollableAncestor(el) {
        let parent = el?.parentElement;
        while (parent && parent !== document.body && parent !== document.documentElement) {
            const style = window.getComputedStyle(parent);
            const overflowX = style.overflowX;
            const overflow = style.overflow;
            if (
                overflowX === "auto" || overflowX === "scroll" ||
                overflow === "auto" || overflow === "scroll"
            ) {
                return parent;
            }
            parent = parent.parentElement;
        }
        return null;
    },
});