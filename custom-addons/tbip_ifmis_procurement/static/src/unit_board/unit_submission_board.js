/** @odoo-module **/

import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import { formatMonetary } from "@web/views/fields/formatters";
import { deserializeDateTime, formatDate } from "@web/core/l10n/dates";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";

const MODEL = "procurement.plan.unit.status";

// Counter groups shown as KPI cards / filter tabs. Keep in line with
// UNIT_STATUS_GROUPS in models/pp_consolidated.py.
const GROUPS = [
    { key: "not_started", label: _t("Not Started"), statuses: ["not_started", "pending"], tone: "muted", icon: "fa-circle-o" },
    { key: "in_progress", label: _t("In Progress"), statuses: ["draft", "pending_hod"], tone: "warning", icon: "fa-pencil" },
    { key: "submitted", label: _t("Submitted"), statuses: ["submitted", "awaiting_adhoc"], tone: "info", icon: "fa-paper-plane" },
    { key: "approved", label: _t("Approved"), statuses: ["approved"], tone: "success", icon: "fa-check" },
];

const STATUS = {
    not_started: { label: _t("Not Started"), tone: "muted" },
    pending: { label: _t("Not Started"), tone: "muted" },
    draft: { label: _t("Draft"), tone: "warning" },
    pending_hod: { label: _t("Waiting HOD"), tone: "warning" },
    submitted: { label: _t("Submitted"), tone: "info" },
    awaiting_adhoc: { label: _t("Awaiting Ad Hoc"), tone: "info" },
    approved: { label: _t("Approved"), tone: "success" },
};

const PAGE_SIZE = 50;
const REMINDABLE = ["not_started", "pending", "draft", "pending_hod"];

/**
 * Unit Submission Status board for the consolidated plan.
 *
 * Reads procurement.plan.unit.status directly (search, filter, sort and paging
 * are done on the server), so it works the same for 10 units or 600.
 */
export class UnitSubmissionBoard extends Component {
    static template = "tbip_ifmis_procurement.UnitSubmissionBoard";
    static props = { "*": true };
    static components = { Dropdown, DropdownItem };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.groups = GROUPS;
        this.state = useState({
            group: null,
            search: "",
            rows: [],
            counts: {},
            all: 0,
            total: 0,
            offset: 0,
            sortField: "status_sequence",
            sortAsc: true,
            loading: true,
            refreshing: false,
            selected: new Set(),
            allMatching: false,
            sending: false,
        });
        this.onSearchInput = debounce(() => {
            this.clearSelection();
            this.state.offset = 0;
            this.load();
        }, 300);
        // Show the saved rows at once, then bring them up to date in the
        // background (plan states change outside this screen).
        onWillStart(async () => {
            await this.load();
            this.refresh();
        });
        onWillUpdateProps(async (next) => {
            if (next.record.resId !== this.props.record.resId) {
                this.state.offset = 0;
                await this.load(next.record.resId);
                this.refresh(next.record.resId);
            }
        });
    }

    // ── data ────────────────────────────────────────────────

    get resId() {
        return this.props.record.resId;
    }

    _domain(resId) {
        const domain = [["consolidated_id", "=", resId]];
        const group = GROUPS.find((g) => g.key === this.state.group);
        if (group) {
            domain.push(["status", "in", group.statuses]);
        }
        const term = this.state.search.trim();
        if (term) {
            domain.push("|", "|",
                ["unit_name", "ilike", term],
                ["unit_code", "ilike", term],
                ["plan_id.name", "ilike", term]);
        }
        return domain;
    }

    get order() {
        const dir = this.state.sortAsc ? "asc" : "desc";
        return this.state.sortField === "status_sequence"
            ? `status_sequence ${dir}, unit_name asc`
            : `${this.state.sortField} ${dir}, id asc`;
    }

    async load(resId = this.resId) {
        if (!resId) {
            Object.assign(this.state, { rows: [], counts: {}, all: 0, total: 0, loading: false });
            return;
        }
        this.state.loading = true;
        const [groups, total, rows] = await Promise.all([
            this.orm.readGroup(MODEL, [["consolidated_id", "=", resId]], ["status"], ["status"]),
            this.orm.searchCount(MODEL, this._domain(resId)),
            this.orm.searchRead(
                MODEL,
                this._domain(resId),
                ["unit_code", "unit_name", "status", "plan_id", "line_count",
                 "estimated_amounts", "currency_id", "plan_updated",
                 "reminder_count", "last_reminder_date", "last_reminder_to", "remind_to"],
                { limit: PAGE_SIZE, offset: this.state.offset, order: this.order }
            ),
        ]);
        const byStatus = {};
        for (const g of groups) {
            byStatus[g.status] = g.status_count;
        }
        const counts = {};
        let all = 0;
        for (const group of GROUPS) {
            counts[group.key] = group.statuses.reduce((s, st) => s + (byStatus[st] || 0), 0);
            all += counts[group.key];
        }
        Object.assign(this.state, { counts, all, total, rows, loading: false });
    }

    // ── derived ─────────────────────────────────────────────

    get doneCount() {
        return (this.state.counts.approved || 0) + (this.state.counts.submitted || 0);
    }

    get donePercent() {
        return this.state.all ? Math.round((100 * this.doneCount) / this.state.all) : 0;
    }

    segmentWidth(key) {
        return this.state.all ? (100 * (this.state.counts[key] || 0)) / this.state.all : 0;
    }

    get pagerText() {
        if (!this.state.total) {
            return "0";
        }
        const from = this.state.offset + 1;
        const to = Math.min(this.state.offset + PAGE_SIZE, this.state.total);
        return `${from}-${to} / ${this.state.total}`;
    }

    get hasPrev() {
        return this.state.offset > 0;
    }

    get hasNext() {
        return this.state.offset + PAGE_SIZE < this.state.total;
    }

    status(row) {
        return STATUS[row.status] || { label: row.status, tone: "muted" };
    }

    // "A / B / Administration" reads as "B · Administration": a bare
    // "Administration" says nothing about which unit it is.
    _nameParts(row) {
        let name = row.unit_name || "";
        // rows built before the Code field carried "[code] " in the name
        name = name.replace(/^\[[^\]]*\]\s*/, "");
        return name.split(" / ");
    }

    // Index of the last segment that is not an "Administration" node:
    // "College / Administration / Administration" is named after the college.
    _baseIndex(parts) {
        let i = parts.length - 1;
        while (i > 0 && /^administration$/i.test(parts[i].trim())) {
            i--;
        }
        return i;
    }

    leafName(row) {
        const parts = this._nameParts(row);
        const i = this._baseIndex(parts);
        return parts.slice(i).join(" · ");
    }

    parentPath(row) {
        const parts = this._nameParts(row);
        return parts.slice(0, this._baseIndex(parts)).join(" / ");
    }

    money(row) {
        return formatMonetary(row.estimated_amounts || 0, {
            currencyId: row.currency_id && row.currency_id[0],
        });
    }

    date(row) {
        return row.plan_updated ? formatDate(deserializeDateTime(row.plan_updated)) : "";
    }

    sortIcon(field) {
        if (this.state.sortField !== field) {
            return "fa-sort text-muted opacity-50";
        }
        return this.state.sortAsc ? "fa-sort-asc" : "fa-sort-desc";
    }

    // ── actions ─────────────────────────────────────────────

    setGroup(key) {
        this.clearSelection();
        this.state.group = this.state.group === key ? null : key;
        this.state.offset = 0;
        this.load();
    }

    clearAll() {
        this.clearSelection();
        this.state.search = "";
        this.state.group = null;
        this.state.offset = 0;
        this.load();
    }

    clearSearch() {
        this.clearSelection();
        this.state.search = "";
        this.state.offset = 0;
        this.load();
    }

    sortBy(field) {
        if (this.state.sortField === field) {
            this.state.sortAsc = !this.state.sortAsc;
        } else {
            this.state.sortField = field;
            this.state.sortAsc = true;
        }
        this.state.offset = 0;
        this.load();
    }

    prev() {
        this.state.offset = Math.max(this.state.offset - PAGE_SIZE, 0);
        this.load();
    }

    next() {
        this.state.offset += PAGE_SIZE;
        this.load();
    }

    async refresh(resId) {
        resId = Number.isInteger(resId) ? resId : this.resId;
        if (!resId) {
            return;
        }
        this.state.refreshing = true;
        try {
            await this.orm.call("procurement.plan.consolidated", "action_refresh_unit_status", [[resId]]);
            await this.load(resId);
        } finally {
            this.state.refreshing = false;
        }
    }

    openPlan(row) {
        if (!row.plan_id) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "procurement.plan",
            res_id: row.plan_id[0],
            views: [[false, "form"]],
            target: "current",
        });
    }

    // ── reminders ───────────────────────────────────────────

    canRemind(row) {
        return REMINDABLE.includes(row.status);
    }

    reminderText(row) {
        if (!row.reminder_count) {
            return "";
        }
        const when = row.last_reminder_date ? formatDate(deserializeDateTime(row.last_reminder_date)) : "";
        return `${_t("Reminded")} ${row.reminder_count}× · ${when}`;
    }

    isSelected(row) {
        return this.state.allMatching || this.state.selected.has(row.id);
    }

    toggleRow(row) {
        if (this.state.allMatching) {
            // leave "all matching" mode, keep the page minus this row
            this.state.allMatching = false;
            this.state.selected = new Set(this.state.rows.map((r) => r.id));
        }
        const sel = new Set(this.state.selected);
        sel.has(row.id) ? sel.delete(row.id) : sel.add(row.id);
        this.state.selected = sel;
    }

    get pageAllSelected() {
        return this.state.rows.length > 0 && this.state.rows.every((r) => this.isSelected(r));
    }

    togglePage() {
        if (this.pageAllSelected) {
            this.clearSelection();
        } else {
            const sel = new Set(this.state.selected);
            this.state.rows.forEach((r) => sel.add(r.id));
            this.state.selected = sel;
        }
    }

    selectAllMatching() {
        this.state.allMatching = true;
    }

    clearSelection() {
        this.state.selected = new Set();
        this.state.allMatching = false;
    }

    get selectedCount() {
        return this.state.allMatching ? this.state.total : this.state.selected.size;
    }

    get showSelectAllBanner() {
        return !this.state.allMatching && this.pageAllSelected && this.state.total > this.state.rows.length;
    }

    async _selectedIds() {
        if (this.state.allMatching) {
            return this.orm.search(MODEL, this._domain(this.resId));
        }
        return [...this.state.selected];
    }

    get pendingCount() {
        return (this.state.counts.not_started || 0) + (this.state.counts.in_progress || 0);
    }

    /** One-click "remind every unit in these statuses" from the menu. */
    async remindStatuses(statuses) {
        const ids = await this.orm.search(MODEL, [
            ["consolidated_id", "=", this.resId], ["status", "in", statuses]]);
        if (!ids.length) {
            this.notification.add(_t("No units in that status."), { type: "info" });
            return;
        }
        this._confirmAndSend(ids);
    }

    remindAllPending() {
        return this.remindStatuses(REMINDABLE);
    }

    remindNotStarted() {
        return this.remindStatuses(["not_started", "pending"]);
    }

    remindInProgress() {
        return this.remindStatuses(["draft", "pending_hod"]);
    }

    remindOne(row) {
        this._confirmAndSend([row.id]);
    }

    async remindSelected() {
        const ids = await this._selectedIds();
        if (ids.length) {
            this._confirmAndSend(ids);
        }
    }

    async _confirmAndSend(ids) {
        const p = await this.orm.call(
            "procurement.plan.consolidated", "get_reminder_preview", [[this.resId], ids]);
        if (!p.remindable) {
            const why = [];
            if (p.today_already) why.push(_t("%s already reminded today", p.today_already));
            if (p.no_recipient) why.push(_t("%s have no HOD / approver set", p.no_recipient));
            if (p.not_due) why.push(_t("%s are submitted or approved", p.not_due));
            this.notification.add(_t("Nothing to send: ") + why.join(", ") + ".", { type: "warning" });
            return;
        }
        const lines = [
            _t("Send a reminder for %(units)s unit(s) to %(people)s person(s)?", { units: p.remindable, people: p.people }),
        ];
        const skipped = [];
        if (p.today_already) skipped.push(_t("%s already reminded today", p.today_already));
        if (p.no_recipient) skipped.push(_t("%s with no HOD / approver set", p.no_recipient));
        if (p.not_due) skipped.push(_t("%s already submitted or approved", p.not_due));
        if (skipped.length) {
            lines.push(_t("Skipped: ") + skipped.join(", ") + ".");
        }
        lines.push(_t("Not started: the unit's HOD gets a notification and email. Draft: the preparer and HOD get a To-Do on the plan. Waiting HOD: the approver gets a To-Do."));
        this.dialog.add(ConfirmationDialog, {
            title: _t("Send Reminders"),
            body: lines.join("\n\n"),
            confirmLabel: _t("Send"),
            confirm: () => this._send(ids),
            cancel: () => {},
        });
    }

    async _send(ids) {
        this.state.sending = true;
        try {
            const r = await this.orm.call(
                "procurement.plan.consolidated", "action_send_unit_reminders", [[this.resId], ids]);
            let msg = _t("%s reminder(s) sent.", r.sent);
            if (r.no_recipient) {
                msg += " " + _t("%s unit(s) skipped: no HOD / approver set.", r.no_recipient);
            }
            this.notification.add(msg, { type: r.sent ? "success" : "warning" });
            this.clearSelection();
            await this.load();
        } finally {
            this.state.sending = false;
        }
    }

    async openHistory() {
        const action = await this.orm.call(
            "procurement.plan.consolidated", "action_open_reminder_history", [[this.resId]]);
        this.action.doAction(action);
    }

    async openListView() {
        const action = await this.orm.call(
            "procurement.plan.consolidated", "action_units_all", [[this.resId]]);
        this.action.doAction(action);
    }
}

registry.category("view_widgets").add("unit_submission_board", {
    component: UnitSubmissionBoard,
});
