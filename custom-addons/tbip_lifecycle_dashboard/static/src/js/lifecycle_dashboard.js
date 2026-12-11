/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { deserializeDate, deserializeDateTime, formatDate, formatDateTime, serializeDateTime } from "@web/core/l10n/dates";
const { DateTime } = luxon;
import { formatFloat } from "@web/core/utils/numbers";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { Component, useExternalListener, useState, onWillStart } from "@odoo/owl";

// Snapshots (before / after comparison) are kept in the browser, one per
// searched scope, so they survive leaving the dashboard to post a document.
const SNAPSHOT_PREFIX = "tbip_lcd_snapshot:";

function readSnapshot(key) {
    try {
        const raw = window.localStorage.getItem(SNAPSHOT_PREFIX + key);
        return raw ? JSON.parse(raw) : null;
    } catch {
        return null;
    }
}

function writeSnapshot(key, snapshot) {
    try {
        if (snapshot) {
            window.localStorage.setItem(SNAPSHOT_PREFIX + key, JSON.stringify(snapshot));
        } else {
            window.localStorage.removeItem(SNAPSHOT_PREFIX + key);
        }
    } catch {
        // Storage unavailable: the snapshot lasts while the page is open.
    }
}

/**
 * Commitment & Obligation Dashboard.
 *
 * Reads a whole organisational scope and accounting combination (Tier 1,
 * organisation, segments and account) for one fiscal year, and reports every
 * commitment and obligation standing against it, whichever document raised it.
 */
export class LifecycleDashboard extends Component {
    static template = "tbip_lifecycle_dashboard.LifecycleDashboard";
    static components = { SelectMenu };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.monetaryFormatter = useService("monetary_formatter");
        useExternalListener(window, "keydown", (ev) => {
            if (ev.key === "Escape" && this.state.dialog) {
                this.closeDialog();
            }
        });
        useExternalListener(window, "monetary-format-changed", (ev) => {
            this.state.scale = ev.detail.format;
            if (ev.detail.scaling !== undefined) {
                this.state.scaling = ev.detail.scaling;
            }
            if (ev.detail.decimalPlaces !== undefined) {
                this.state.decimalPlaces = ev.detail.decimalPlaces;
            }
        });
        // Close the Favourites menu on a click outside it.
        useExternalListener(window, "pointerdown", (ev) => {
            if (this.state.favOpen && !ev.target.closest(".o_lifecycle_favpicker")) {
                this.state.favOpen = false;
            }
        });

        this.state = useState({
            scale: this.monetaryFormatter.getFormat() || "default",
            scaling: this.monetaryFormatter.getScaling ? this.monetaryFormatter.getScaling() : "fixed",
            decimalPlaces: this.monetaryFormatter.getDecimalPlaces ? this.monetaryFormatter.getDecimalPlaces() : 2,
            options: null,
            scope: {
                fiscalYearId: false,
                tier1Id: false,
                organisationId: false,
                segments: {},
                accountId: false,
            },
            // Which table is expanded, if any: false | "organisations" | "movements".
            dialog: false,
            // Page of the organisation table, held in the browser — every row
            // is already loaded, so paging costs nothing.
            orgPage: 1,
            // Organisation rows opened to show the organisations under them.
            orgExpanded: {},
            // All movements, fetched only when the expanded view asks for them.
            allMovements: null,
            // Future-year movements shown in the dialog, and the year they cover.
            futureMovements: null,
            futureYearLabel: "",
            // Text typed in the dialog's search box.
            dialogQuery: "",
            // Movement types the dialog lists (false = all), and its title,
            // when a lifecycle step or a card figure opened it.
            dialogTypes: false,
            dialogTypeLabel: "",
            // Source of Fund whose movements the dialog lists (false = any,
            // "none" = lines without one).
            dialogFund: false,
            // Group by of the movement dialogs ("" = none).
            groupBy: "",
            // The scope controls fold away when Search is pressed, so the
            // figures get the height; "Change" opens them again.
            scopeOpen: true,
            loading: false,
            error: null,
            data: null,
            // Favourite searches (ir.filters) and the Favourites menu.
            favourites: [],
            favOpen: false,
            favName: "",
            favShared: false,
            // Snapshot of the searched scope (before / after comparison), and
            // the key of that scope.
            snapshot: null,
            searchedKey: "",
        });

        // The Segment Combination view opens on its filters only: the
        // position is loaded when the user presses Search.
        onWillStart(async () => {
            const [, favourites] = await Promise.all([
                this.loadOptions(),
                this.orm.call("lifecycle.dashboard", "get_favourites", []),
            ]);
            this.state.favourites = favourites || [];
        });
    }

    // ------------------------------------------------------------------
    // Scope
    // ------------------------------------------------------------------

    /** Scope options, fetched once. */
    async loadOptions() {
        if (this.state.options) {
            return;
        }
        this.state.loading = true;
        try {
            const options = await this.orm.call(
                "lifecycle.dashboard", "get_position_filters", []
            );
            this.state.options = options;
            const scope = this.state.scope;
            scope.fiscalYearId = scope.fiscalYearId || options.default_fiscal_year_id;
            scope.tier1Id = scope.tier1Id || options.default_tier1_id;
            scope.accountId = scope.accountId || false;
            if (options.segments) {
                options.segments.forEach(segment => {
                    if (scope.segments[segment.number] === undefined) {
                        scope.segments[segment.number] = false;
                    }
                });
            }
        } finally {
            this.state.loading = false;
        }
    }

    /** Organisations sitting under the chosen Tier 1. */
    get organisationsUnderTier() {
        const options = this.state.options;
        if (!options) {
            return [];
        }
        const tier = options.tier1.find((t) => t.id === this.state.scope.tier1Id);
        return tier ? tier.children : [];
    }

    get tier1Choices() {
        const choices = [{ value: false, label: "— All Ministries (Nation) —" }];
        (this.state.options?.tier1 || []).forEach(t => {
            choices.push({ value: t.id, label: t.name });
        });
        return choices;
    }

    get organisationChoices() {
        if (!this.state.scope.tier1Id) {
            return [{ value: false, label: "— All Organizations —" }];
        }
        const choices = [{ value: false, label: "All Organizations under the Parent Organization" }];
        choices.push({ value: "direct", label: "Only the Parent Organization (Direct Postings)" });
        this.organisationsUnderTier.forEach(org => {
            choices.push({ value: org.id, label: org.name });
        });
        return choices;
    }

    segmentChoices(segment) {
        const choices = [
            { value: false, label: "— All —" },
            { value: "none", label: "(none)" },
        ];
        (segment.accounts || []).forEach(a => {
            choices.push({ value: a.id, label: a.name });
        });
        return choices;
    }

    get accountChoices() {
        const choices = [{ value: false, label: "— All —" }];
        (this.state.options?.accounts || []).forEach(a => {
            // The name may already start with the code (display name).
            const prefix = a.code && !(a.name || "").startsWith(a.code) ? a.code + " " : "";
            choices.push({ value: a.id, label: prefix + (a.name || "") });
        });
        return choices;
    }

    /** Label of the selected choice: the filter's tooltip when it is clamped. */
    choiceLabel(choices, value) {
        const choice = (choices || []).find(c => c.value === value);
        return choice ? choice.label : "";
    }

    onScopeChange(field, ev) {
        const raw = ev.target.value;
        let value;
        if (field === "segments") {
            value = raw;
        } else if (raw === "direct") {
            value = "direct";
        } else {
            value = parseInt(raw, 10) || false;
        }
        this.state.scope[field] = value;
        if (field === "tier1Id") {
            // A new ministry means a new set of organisations beneath it.
            this.state.scope.organisationId = false;
        }
        this.state.orgPage = 1;
    }

    onScopeSelect(field, value) {
        this.state.scope[field] = value;
        if (field === "tier1Id") {
            this.state.scope.organisationId = false;
        }
        this.state.orgPage = 1;
    }

    onScopeSegmentChange(number, ev) {
        this.state.scope.segments[number] = ev.target.value || false;
        this.state.orgPage = 1;
    }

    onScopeSegmentSelect(number, value) {
        this.state.scope.segments[number] = value;
        this.state.orgPage = 1;
    }

    goToPage(page) {
        this.state.orgPage = page;
    }

    get orgOffset() {
        return (this.state.orgPage - 1) * (this.organisations.per_page || 10);
    }

    get orgPages() {
        const per = this.organisations.per_page || 10;
        return Math.max(1, Math.ceil((this.organisations.count || 0) / per));
    }

    /** The slice of organisations the card shows. */
    get pagedOrganisations() {
        const per = this.organisations.per_page || 10;
        return this.organisations.rows.slice(this.orgOffset, this.orgOffset + per);
    }

    // ------------------------------------------------------------------
    // Expanded tables
    //
    // Both lists run long. Rather than growing the page, either opens over it
    // with every row in view.
    // ------------------------------------------------------------------

    openOrganisations() {
        this.state.dialogQuery = "";
        this.state.dialog = "organisations";
    }

    async openMovements() {
        // The card only ever holds the newest few; the rest are fetched once,
        // on demand, and kept until the scope changes.
        if (!this.state.allMovements) {
            const scope = this.state.scope;
            this.state.loading = true;
            try {
                const result = await this.orm.call(
                    "lifecycle.dashboard", "fetch_position",
                    [scope.fiscalYearId, scope.tier1Id, scope.organisationId,
                    scope.segments, scope.accountId ? [scope.accountId] : [], 0]
                );
                this.state.allMovements = (result && result.movements) || [];
            } catch (error) {
                this.notification.add(_t("Could not load the movements."), {
                    type: "danger",
                });
                throw error;
            } finally {
                this.state.loading = false;
            }
        }
        this.state.dialogQuery = "";
        this.state.dialogTypes = false;
        this.state.dialogTypeLabel = "";
        this.state.dialogFund = false;
        this.state.dialog = "movements";
    }

    /** A lifecycle step clicked: the movements of that step only. */
    async openStepMovements(node) {
        if (!node.movements) {
            return;
        }
        await this.openTypeMovements([node.key], node.label);
    }

    /**
     * A card figure clicked: the movements behind it. ``types`` false lists
     * every movement (Balance), else the movement types the figure adds up.
     */
    async openTypeMovements(types, label) {
        await this.openMovements();
        this.state.dialogTypes = types;
        this.state.dialogTypeLabel = label;
    }

    closeDialog() {
        this.state.dialog = false;
        this.state.dialogQuery = "";
        this.state.dialogTypes = false;
        this.state.dialogTypeLabel = "";
        this.state.dialogFund = false;
    }

    /** A Source of Fund row: every movement of that fund in the scope. */
    async openFundMovements(row) {
        await this.openMovements();
        this.state.dialogFund = row.id;
        this.state.dialogTypeLabel = row.name;
    }

    /** Group by choices of the movement dialogs. */
    get groupByChoices() {
        return [
            { value: "", label: _t("No grouping") },
            { value: "type", label: _t("Movement") },
            { value: "organisation", label: _t("Organization") },
            { value: "fund", label: _t("Source of Fund") },
            { value: "account", label: _t("Account") },
            { value: "document", label: _t("Document") },
            { value: "source", label: _t("Source / Type") },
            { value: "month", label: _t("Month") },
        ];
    }

    _groupKey(item, groupBy) {
        switch (groupBy) {
            case "type":
                return this.typeLabel(item.type);
            case "organisation":
                return item.organisation || _t("(no organisation)");
            case "fund":
                return item.fund || _t("(no Source of Fund)");
            case "account":
                return (item.account && item.account.name) || _t("(no account)");
            case "document":
                return item.document || _t("(no document)");
            case "source":
                return (item.source && (item.source.display || item.source.label)) || _t("(none)");
            case "month":
                return item.date ? item.date.slice(0, 7) : _t("(no date)");
        }
        return "";
    }

    /**
     * Rows of a movement table, in groups: one group with every row unless
     * ``grouped`` and a Group by is chosen. Each group carries its count and
     * the sum of its amounts as the ledger reads them.
     */
    movementGroups(rows, grouped) {
        const groupBy = grouped ? this.state.groupBy : "";
        if (!groupBy) {
            return [{ key: "all", label: false, rows, count: rows.length, total: 0 }];
        }
        const groups = new Map();
        for (const item of rows) {
            const key = this._groupKey(item, groupBy);
            if (!groups.has(key)) {
                groups.set(key, { key, label: key, rows: [], count: 0, total: 0 });
            }
            const group = groups.get(key);
            group.rows.push(item);
            group.count += 1;
            group.total += item.signed_amount || 0;
        }
        const list = [...groups.values()];
        if (groupBy === "month") {
            list.sort((a, b) => a.key.localeCompare(b.key));
        } else {
            list.sort((a, b) => a.label.localeCompare(b.label));
        }
        return list;
    }

    /**
     * Movements dated after the selected fiscal year (multi-year contracts),
     * for one future year (`row`) or all of them.
     */
    async openFutureMovements(row = false) {
        const scope = this.state.scope;
        this.state.loading = true;
        try {
            const result = await this.orm.call(
                "lifecycle.dashboard", "fetch_future_movements",
                [scope.fiscalYearId, scope.tier1Id, scope.organisationId,
                scope.segments, scope.accountId ? [scope.accountId] : [],
                row ? row.id : false]
            );
            this.state.futureMovements = (result && result.movements) || [];
            this.state.futureYearLabel = row ? row.name : _t("All future years");
        } catch (error) {
            this.notification.add(_t("Could not load the future-year movements."), {
                type: "danger",
            });
            throw error;
        } finally {
            this.state.loading = false;
        }
        this.state.dialogQuery = "";
        this.state.dialog = "future";
    }

    /** Budget balance of the exact combination, or null. */
    get budget() {
        return (this.state.data && this.state.data.budget) || null;
    }

    /** Commitments of the scope grouped by Source of Fund. */
    get funds() {
        return (this.state.data && this.state.data.funds)
            || { segment: false, rows: [], total: {}, count: 0 };
    }

    get future() {
        return (this.state.data && this.state.data.future)
            || { rows: [], total: {}, count: 0 };
    }

    /** Every row of the open dialog, before the search box narrows it. */
    get dialogAllRows() {
        if (this.state.dialog === "organisations") {
            return this.organisations.rows;
        }
        if (this.state.dialog === "future") {
            return this.state.futureMovements || [];
        }
        let rows = this.state.allMovements || [];
        const types = this.state.dialogTypes;
        if (types) {
            rows = rows.filter((row) => types.includes(row.type));
        }
        const fund = this.state.dialogFund;
        if (fund) {
            rows = rows.filter((row) => (fund === "none" ? !row.fund_id : row.fund_id === fund));
        }
        return rows;
    }

    /** Text of a row the search box looks in: its values, one level deep. */
    _rowText(row) {
        const parts = [];
        for (const value of Object.values(row || {})) {
            if (value && typeof value === "object") {
                for (const inner of Object.values(value)) {
                    if (typeof inner === "string" || typeof inner === "number") {
                        parts.push(inner);
                    }
                }
            } else if (typeof value === "string" || typeof value === "number") {
                parts.push(value);
            }
        }
        if (row && row.date) {
            parts.push(this.formatDay(row.date));
        }
        return parts.join(" ").toLowerCase();
    }

    /** Rows of the open dialog matching every word typed in its search box. */
    get dialogRows() {
        const rows = this.dialogAllRows;
        const words = (this.state.dialogQuery || "").toLowerCase().split(/\s+/).filter(Boolean);
        if (!words.length) {
            return rows;
        }
        return rows.filter((row) => {
            const text = this._rowText(row);
            return words.every((word) => text.includes(word));
        });
    }

    get dialogTitle() {
        // While searching: "shown of total".
        const count = this.state.dialogQuery
            ? _t("%s of %s", this.dialogRows.length, this.dialogAllRows.length)
            : String(this.dialogAllRows.length);
        if (this.state.dialog === "organisations") {
            return _t("Organization Summary — %s organisations", count);
        }
        if (this.state.dialog === "future") {
            return _t("Future-Year Movements — %s (%s)", this.state.futureYearLabel, count);
        }
        if (this.state.dialog === "movements" && this.state.dialogTypeLabel) {
            return _t("%s — %s movements", this.state.dialogTypeLabel, count);
        }
        return _t("All Movements — %s", count);
    }

    isOrgExpanded(row) {
        return Boolean(this.state.orgExpanded[row.id || "none"]);
    }

    /** Show or hide the organisations under an Organization Summary row. */
    toggleOrg(row) {
        const key = row.id || "none";
        this.state.orgExpanded[key] = !this.state.orgExpanded[key];
    }

    /** Clicking an organisation narrows the scope to it. */
    drillInto(organisationId) {
        if (!organisationId) {
            return;
        }
        this.state.scope.organisationId = organisationId;
        this.state.dialog = false;
        this.applyScope();
    }

    /** Narrow the scope to one Source of Fund ("none": lines without one). */
    drillFund(row) {
        const number = this.funds.segment;
        if (!number) {
            return;
        }
        this.state.scope.segments[number] = row.id === "none" ? "none" : row.id;
        this.state.dialog = false;
        this.applyScope();
    }

    toggleScope() {
        this.state.scopeOpen = !this.state.scopeOpen;
    }

    /**
     * Reset every scope and combination control to its default (default
     * fiscal year and Tier 1, everything else "All") and go back to the
     * filters only, until the next Search.
     */
    clearScope() {
        const options = this.state.options;
        const scope = this.state.scope;
        scope.fiscalYearId = (options && options.default_fiscal_year_id) || false;
        scope.tier1Id = (options && options.default_tier1_id) || false;
        scope.organisationId = false;
        scope.accountId = false;
        for (const number of Object.keys(scope.segments)) {
            scope.segments[number] = false;
        }
        this.state.data = null;
        this.state.error = null;
        this.state.dialog = false;
        this.state.allMovements = null;
        this.state.futureMovements = null;
        this.state.orgPage = 1;
        this.state.scopeOpen = true;
    }

    // ------------------------------------------------------------------
    // Favourites
    // ------------------------------------------------------------------

    /** The scope as saved in a favourite. */
    _snapshot() {
        const scope = this.state.scope;
        return {
            fiscal_year_id: scope.fiscalYearId || false,
            tier1_id: scope.tier1Id || false,
            organisation_id: scope.organisationId || false,
            segments: { ...scope.segments },
            account_id: scope.accountId || false,
        };
    }

    /**
     * Put a favourite's scope back into the controls. Values that no longer
     * exist (a deleted organisation, segment value or account) fall back to
     * "All". Returns false when the favourite's fiscal year is gone.
     */
    _applySnapshot(search) {
        const options = this.state.options;
        if (!options || !search) {
            return false;
        }
        if (!options.fiscal_years.some((fy) => fy.id === search.fiscal_year_id)) {
            return false;
        }
        const scope = this.state.scope;
        scope.fiscalYearId = search.fiscal_year_id;
        const tier = options.tier1.find((t) => t.id === search.tier1_id);
        scope.tier1Id = tier ? tier.id : false;
        const org = search.organisation_id;
        scope.organisationId = tier && (org === "direct" || tier.children.some((c) => c.id === org))
            ? org : false;
        const saved = search.segments || {};
        for (const segment of options.segments || []) {
            const value = saved[segment.number];
            const known = value === "none"
                || (segment.accounts || []).some((a) => a.id === Number(value));
            scope.segments[segment.number] = value && known ? (value === "none" ? "none" : Number(value)) : false;
        }
        scope.accountId = (options.accounts || []).some((a) => a.id === search.account_id)
            ? search.account_id : false;
        return true;
    }

    favouriteTitle(favourite) {
        return _t("Apply %s", favourite.name);
    }

    toggleFavourites() {
        this.state.favOpen = !this.state.favOpen;
    }

    async applyFavourite(favourite) {
        this.state.favOpen = false;
        if (!this._applySnapshot(favourite.search)) {
            this.notification.add(_t("The fiscal year of this favourite no longer exists."), { type: "warning" });
            return;
        }
        await this.applyScope(true);
    }

    async saveFavourite() {
        const name = (this.state.favName || "").trim();
        if (!name) {
            return;
        }
        this.state.favourites = await this.orm.call("lifecycle.dashboard", "save_favourite", [
            name, this._snapshot(), this.state.favShared,
        ]);
        this.state.favName = "";
        this.state.favShared = false;
        this.notification.add(_t("Search saved as “%s”.", name), { type: "success" });
    }

    onFavName(ev) {
        this.state.favName = ev.target.value;
        if (ev.key === "Enter") {
            this.saveFavourite();
        }
    }

    onFavShared(ev) {
        this.state.favShared = ev.target.checked;
    }

    async deleteFavourite(favourite) {
        this.state.favourites = await this.orm.call(
            "lifecycle.dashboard", "delete_favourite", [favourite.id]);
    }

    // ------------------------------------------------------------------
    // Snapshot: compare the figures before and after a transaction
    // ------------------------------------------------------------------

    /** Key of the scope in the controls (fiscal year, organisation, segments, account). */
    _scopeKey() {
        const snap = this._snapshot();
        const segments = Object.keys(snap.segments).sort((a, b) => a - b)
            .map((n) => `${n}=${snap.segments[n] || ""}`).join(",");
        return [snap.fiscal_year_id, snap.tier1_id, snap.organisation_id, segments, snap.account_id].join("|");
    }

    /** The figures compared, as the cards show them. */
    _figures(data) {
        const k = (data && data.kpis) || {};
        const rail = {};
        for (const node of (data && data.rail) || []) {
            rail[node.key] = node.amount || 0;
        }
        return {
            commitment: Math.abs(k.commitment || 0),
            commitment_released: Math.abs(k.commitment_released || 0),
            commitment_open: k.commitment_open || 0,
            obligation: Math.abs(k.obligation || 0),
            obligation_settled: Math.abs(k.obligation_settled || 0),
            obligation_open: k.obligation_open || 0,
            balance: k.balance || 0,
            budget_available: data && data.budget ? (data.budget.available || 0) : 0,
            rail,
        };
    }

    takeSnapshot() {
        const data = this.state.data;
        if (!data || !this.state.searchedKey) {
            return;
        }
        const snapshot = {
            scope_key: this.state.searchedKey,
            taken_at: serializeDateTime(DateTime.now()),
            max_line_id: data.max_line_id || 0,
            movement_count: data.movement_count || 0,
            figures: this._figures(data),
        };
        this.state.snapshot = snapshot;
        writeSnapshot(snapshot.scope_key, snapshot);
        // The figures on screen are the snapshot: nothing has changed yet.
        data.changes = [];
        data.changes_count = 0;
        this.notification.add(
            _t("Snapshot taken at %s. Post your transaction, then press Search or Refresh to compare.",
                formatDateTime(DateTime.now())),
            { type: "info" });
    }

    clearSnapshot() {
        if (this.state.snapshot) {
            writeSnapshot(this.state.snapshot.scope_key, null);
        }
        this.state.snapshot = null;
        if (this.state.data) {
            this.state.data.changes = [];
            this.state.data.changes_count = 0;
        }
    }

    /** Reload the searched scope, keeping the controls as they are. */
    async refresh() {
        await this.applyScope(false);
    }

    /** True when a snapshot of the scope on screen exists. */
    get comparing() {
        return Boolean(this.state.data && this.state.snapshot
            && this.state.snapshot.scope_key === this.state.searchedKey);
    }

    /** Current − snapshot of one figure (``rail.<key>`` for a lifecycle step). */
    delta(key) {
        if (!this.comparing) {
            return 0;
        }
        const before = this.state.snapshot.figures || {};
        const now = this._figures(this.state.data);
        let value;
        if (key.startsWith("rail.")) {
            const node = key.slice(5);
            value = (now.rail[node] || 0) - ((before.rail || {})[node] || 0);
        } else {
            value = (now[key] || 0) - (before[key] || 0);
        }
        return Math.abs(value) < 0.005 ? 0 : value;
    }

    /** "Before: X" of one figure, for the change chip's tooltip. */
    beforeTitle(key) {
        if (!this.comparing) {
            return "";
        }
        const before = this.state.snapshot.figures || {};
        const value = key.startsWith("rail.") ? (before.rail || {})[key.slice(5)] : before[key];
        return _t("Before: %s", this.formatAmount(value || 0));
    }

    deltaLabel(value) {
        return `${value > 0 ? "+" : "−"}${this.formatAmount(Math.abs(value))}`;
    }

    get snapshotLabel() {
        const taken = this.state.snapshot && deserializeDateTime(this.state.snapshot.taken_at);
        return _t("Compared with the snapshot of %s", taken && taken.isValid ? formatDateTime(taken) : "");
    }

    get snapshotTitle() {
        return this.comparing
            ? _t("Replace the snapshot (%s) with the figures on screen", this.snapshotLabel)
            : _t("Keep the figures on screen, to compare them after your next transaction");
    }

    get changes() {
        return (this.state.data && this.state.data.changes) || [];
    }

    get changesLabel() {
        const data = this.state.data || {};
        const count = data.changes_count || 0;
        return count > this.changes.length
            ? _t("%(shown)s of %(count)s movement(s) since the snapshot", { shown: this.changes.length, count })
            : _t("%s movement(s) since the snapshot", count);
    }

    /** One line describing the searched scope, shown while the controls are folded. */
    get scopeSummary() {
        const scope = this.scope;
        if (!scope) {
            return "";
        }
        const parts = [scope.fiscal_year.name, scope.tier1.name];
        if (scope.organisation) {
            parts.push(scope.organisation.name);
        }
        const narrowed = scope.segment_count + scope.account_count;
        if (narrowed) {
            parts.push(_t("%s filter(s)", narrowed));
        }
        return parts.filter(Boolean).join(" · ");
    }

    /**
     * Load the position of the chosen scope. ``fold``: the Search button
     * folds the controls once the figures are in; a change of Parent
     * Organization, Organization or Account reloads with them left open.
     */
    async applyScope(fold = false) {
        const scope = this.state.scope;
        if (!scope.fiscalYearId) {
            this.state.error = _t("Select a fiscal year to start.");
            return;
        }
        this.state.loading = true;
        this.state.error = null;
        // A new scope invalidates the full movement list, the page and the
        // opened organisation rows.
        this.state.orgExpanded = {};
        this.state.allMovements = null;
        this.state.futureMovements = null;
        this.state.orgPage = 1;

        const key = this._scopeKey();
        const snapshot = (this.state.snapshot && this.state.snapshot.scope_key === key)
            ? this.state.snapshot : readSnapshot(key);

        try {
            const result = await this.orm.call(
                "lifecycle.dashboard",
                "fetch_position",
                [scope.fiscalYearId, scope.tier1Id, scope.organisationId,
                scope.segments, scope.accountId ? [scope.accountId] : [],
                false, (snapshot && snapshot.max_line_id) || false]
            );
            if (result.error) {
                this.state.data = null;
                this.state.error = result.error;
            } else {
                this.state.data = result;
                this.state.searchedKey = key;
                this.state.snapshot = snapshot || null;
                if (fold) {
                    this.state.scopeOpen = false;
                }
            }
        } catch (error) {
            this.state.data = null;
            this.notification.add(_t("Could not load the position."), {
                type: "danger",
            });
            throw error;
        } finally {
            this.state.loading = false;
        }
    }

    // ------------------------------------------------------------------
    // Position getters
    // ------------------------------------------------------------------

    get scope() {
        return (this.state.data && this.state.data.scope) || null;
    }

    get railNodes() {
        return (this.state.data && this.state.data.rail) || [];
    }

    get organisations() {
        return (this.state.data && this.state.data.organisations)
            || { rows: [], total: {}, count: 0, page: 1, pages: 1 };
    }

    get movements() {
        return (this.state.data && this.state.data.movements) || [];
    }

    get pageNumbers() {
        return Array.from({ length: Math.min(this.orgPages, 5) }, (_v, i) => i + 1);
    }

    // ------------------------------------------------------------------
    // Data
    // ------------------------------------------------------------------

    get combination() {
        return (this.state.data && this.state.data.combination) || null;
    }

    /** The position's figures, over the movements it lists. */
    get amounts() {
        return (this.state.data && this.state.data.kpis) || {};
    }

    get warnings() {
        return (this.combination && this.combination.warnings) || [];
    }

    typeLabel(typeKey) {
        return ((this.state.data && this.state.data.type_labels) || {})[typeKey] || typeKey;
    }

    // ------------------------------------------------------------------
    // Donuts
    // ------------------------------------------------------------------

    /** Open share of what was raised, 0–100, for the summary donuts. */
    openPercent(open, raised) {
        if (!raised) {
            return 0;
        }
        const pct = (Math.abs(open) / Math.abs(raised)) * 100;
        return Math.max(0, Math.min(100, pct));
    }

    get commitmentOpenPct() {
        return this.openPercent(this.amounts.commitment_open, this.amounts.commitment);
    }

    get obligationOpenPct() {
        return this.openPercent(this.amounts.obligation_open, this.amounts.obligation);
    }

    /** Circumference 100 keeps the dash array a straight percentage. */
    dash(percent) {
        const value = Math.max(0, Math.min(100, percent || 0));
        return `${value} ${100 - value}`;
    }

    formatPercent(value) {
        const rounded = Math.round((value || 0) * 100) / 100;
        return `${rounded}%`;
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------

    openDocument(model, resId) {
        if (!model || !resId) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
            target: "new",
        });
    }

    // ------------------------------------------------------------------
    // Formatting
    // ------------------------------------------------------------------

    formatAmount(amount) {
        let scaledAmount = amount || 0;
        let suffix = "";
        let divisor = 1;

        if (this.state.scale === 'k') {
            divisor = 1000;
            suffix = "K";
        } else if (this.state.scale === 'm') {
            divisor = 1000000;
            suffix = "M";
        } else if (this.state.scale === 'b') {
            divisor = 1000000000;
            suffix = "B";
        }

        if (this.state.scaling !== "fixed" && divisor > 1 && Math.abs(amount || 0) < divisor) {
            scaledAmount = amount || 0;
            suffix = "";
        } else {
            scaledAmount = (amount || 0) / divisor;
        }

        const currency = (this.state.data && this.state.data.currency) || {};
        let decimals = this.state.decimalPlaces !== undefined ? this.state.decimalPlaces : (currency.decimals === undefined ? 2 : currency.decimals);
        const value = formatFloat(scaledAmount, { digits: [false, decimals] });
        if (!currency.symbol) {
            return value + suffix;
        }
        return currency.position === "after"
            ? `${value}${suffix} ${currency.symbol}`
            : `${currency.symbol} ${value}${suffix}`;
    }

    formatDay(value) {
        if (!value) {
            return "";
        }
        const date = deserializeDate(value);
        return date.isValid ? formatDate(date) : value;
    }

    amountClass(amount) {
        if (!amount) {
            return "text-muted";
        }
        return amount < 0 ? "o_lifecycle_out" : "o_lifecycle_in";
    }
}

registry.category("actions").add("tbip_lifecycle_dashboard.action", LifecycleDashboard);
