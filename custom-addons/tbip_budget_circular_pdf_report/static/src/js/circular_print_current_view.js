/** @odoo-module **/
// Copyright (C) Techno Brain Group
//
// Injects live search / group-by / fold state for budget.circular annex tabs
// into the Budget Circular PDF report action context.
//
// Also sends the currently selected monetary display format
// (same approach as tbip_budget_plan_pdf_report/budget_plan_report_format.js):
//   monetary_format  -> default / k / m / b
// and keeps the hidden budget.circular.monetary_format field in sync with the
// global dropdown (background call, never blocks printing).

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";
import { actionService } from "@web/webclient/actions/action_service";
import { onMounted, onWillUnmount } from "@odoo/owl";

const CIRCULAR_MODEL  = "budget.circular";
const CIRCULAR_FIELDS = ["revenue_detail_ids", "expenditure_detail_ids", "calendar_line_ids", "document_record_ids"];
const REPORT_PREFIX   = "tbip_budget_circular_pdf_report.";

// Mounted circular annex X2ManyFields (filled by the X2ManyField patch below).
const activeCircularFields = new Map();


// ===========================================================================
// Monetary display format (tbip_monetary_formatter service)
//
// The service is read at print time; the "monetary-format-changed" event is
// only a fallback if the service is not available.
// ===========================================================================

const VALID_FORMATS = ["default", "k", "m", "b"];

let lastBroadcastFormat = null;

function getCurrentMonetaryFormat(env) {
    try {
        const svc = env?.services?.["monetary_formatter"];
        if (svc && typeof svc.getFormat === "function") {
            const f = svc.getFormat();
            if (VALID_FORMATS.includes(f)) {
                return f;
            }
        }
    } catch {}
    return lastBroadcastFormat || "default";
}

function getMonetaryContext(env) {
    return {
        monetary_format: getCurrentMonetaryFormat(env),
    };
}

/**
 * Sync the hidden budget.circular.monetary_format field.
 * Fire-and-forget: never awaited, so it can't delay printing. The report
 * itself always gets the live format through the context.
 */
function syncMonetaryFormat(env, resId, format) {
    if (!env || !Number.isInteger(resId) || resId <= 0) return;
    if (!VALID_FORMATS.includes(format)) return;
    env.services.orm
        .call(CIRCULAR_MODEL, "action_sync_monetary_format", [[resId], format])
        .catch(() => {});
}

// Global dropdown changed → sync the open (saved) Budget Circular in background.
window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    if (!VALID_FORMATS.includes(fmt)) return;
    lastBroadcastFormat = fmt;
    // Any mounted annex field of the open circular gives us its record id.
    const field = activeCircularFields.values().next().value;
    const resId = field?.props?.record?.resId;
    if (resId) {
        syncMonetaryFormat(field.env, resId, fmt);
    }
});


// Report handler: runs right before the report is downloaded, whichever way
// the report action was triggered. sequence 1 so it runs before any other
// report handler that may take over the download (e.g. a PDF preview handler
// returning true). Only adds the monetary format key; every existing context
// key is kept.
registry
    .category("ir.actions.report handlers")
    .add("tbip_budget_circular_pdf_report_format_handler", async (action, options, env) => {
        if (
            action.report_type === "qweb-pdf" &&
            (action.report_name || "").startsWith(REPORT_PREFIX)
        ) {
            action.context = {
                ...(action.context || {}),
                ...getMonetaryContext(env),
            };
        }
        return false;
    }, { sequence: 1 });


// ---------------------------------------------------------------------------
// DOM helpers
// ---------------------------------------------------------------------------

function getFieldEl(field) {
    const name = field?.props?.name || field?.name;
    if (!name) return null;
    return document.querySelector(
        `.o_field_widget[name="${name}"], [name="${name}"].o_field_x2many`
    ) || null;
}

function buildDpToResId(field, fieldName) {
    const map = new Map();
    try {
        for (const rec of field.props.record.data[fieldName]?.records || []) {
            if (rec?.id != null && rec?.resId != null) {
                map.set(String(rec.id), rec.resId);
            }
        }
    } catch {}
    return map;
}

// ---------------------------------------------------------------------------
// Capture fold state from DOM
// ---------------------------------------------------------------------------

function captureFoldStateFromDom(field, fieldName) {
    const el = getFieldEl(field);
    if (!el) return null;
    const tbody = el.querySelector("tbody.o_list_values, tbody");
    if (!tbody) return null;

    // Support two group-header renderers:
    // 1. tbip_one2many_searchable: tr.o2m_group_header + .o2m_group_caret (▼/▶)
    // 2. Standard Odoo 18 list:    tr.o_group_header   + .o_group_header .o_toggle_fold
    const hasO2mGroups  = !!tbody.querySelector(":scope > tr.o2m_group_header");
    const hasOdooGroups = !!tbody.querySelector(":scope > tr.o_group_header");
    if (!hasO2mGroups && !hasOdooGroups) return null;

    const dpToRes = buildDpToResId(field, fieldName);
    const roots = [], stack = [];

    for (const row of tbody.querySelectorAll(":scope > tr")) {

        // ── tbip_one2many_searchable group header ────────────────────────────
        if (row.classList.contains("o2m_group_header")) {
            const depth    = parseInt(row.dataset.depth || "0", 10) || 0;
            const caret    = row.querySelector(".o2m_group_caret");
            const expanded = caret ? caret.textContent.trim() === "▼" : false;
            // Capture the group label text for label-based matching on the server
            const labelEl  = row.querySelector(".o2m_group_name, .o_group_name, td");
            const label    = labelEl ? labelEl.textContent.trim().replace(/\s*\(\d+\)\s*$/, "").trim() : "";
            const node     = { ids: [], expanded, label, children: [] };
            while (stack.length > depth) stack.pop();
            (stack.length ? stack[stack.length - 1].children : roots).push(node);
            stack.push(node);

        // ── Standard Odoo 18 group header ───────────────────────────────────
        } else if (row.classList.contains("o_group_header")) {
            const depth = parseInt(row.dataset.groupLevel || row.dataset.depth || "0", 10) || 0;
            const toggle   = row.querySelector(".o_toggle_fold, [aria-expanded]");
            let   expanded = true;
            if (toggle) {
                if (toggle.getAttribute("aria-expanded") === "false") {
                    expanded = false;
                } else if (toggle.classList.contains("fa-caret-right") ||
                           row.classList.contains("o_group_closed")) {
                    expanded = false;
                } else if (toggle.classList.contains("fa-caret-down")) {
                    expanded = true;
                }
            }
            if (row.classList.contains("o_group_closed")) expanded = false;
            const labelEl = row.querySelector(".o_group_name, td");
            const label   = labelEl ? labelEl.textContent.trim().replace(/\s*\(\d+\)\s*$/, "").trim() : "";
            const node = { ids: [], expanded, label, children: [] };
            while (stack.length > depth) stack.pop();
            (stack.length ? stack[stack.length - 1].children : roots).push(node);
            stack.push(node);

        // ── Data row (both renderers) ────────────────────────────────────────
        } else if (row.classList.contains("o_data_row")) {
            const resId = dpToRes.get(String(row.dataset.id));
            if (resId != null) for (const a of stack) a.ids.push(resId);
        }
    }
    return roots;
}

// ---------------------------------------------------------------------------
// Read groupBy from ALL available sources on a mounted X2ManyField
// ---------------------------------------------------------------------------

function getGroupBy(field) {
    // Source 1: tbip_one2many_searchable's SearchModel (non-editable lists)
    try {
        const gb = field._searchModelRef?.groupBy;
        if (Array.isArray(gb) && gb.length) return gb;
    } catch {}

    // Source 2: The list model's own groupBy (editable lists, Odoo 18)
    try {
        const gb = field.model?.root?.groupBy;
        if (Array.isArray(gb) && gb.length) return gb;
    } catch {}

    // Source 3: The list's internal list model
    try {
        const list = field.props?.record?.data?.[field.props?.name];
        const gb   = list?.groupBy;
        if (Array.isArray(gb) && gb.length) return gb;
    } catch {}

    return [];
}

function getDomain(field) {
    // Source 1: tbip_one2many_searchable SearchModel
    try {
        const d = field._searchModelRef?.domain;
        if (Array.isArray(d) && d.length) return d;
    } catch {}

    // Source 2: list model domain
    try {
        const d = field.model?.root?.domain;
        if (Array.isArray(d) && d.length) return d;
    } catch {}

    return [];
}

// ---------------------------------------------------------------------------
// Track mounted circular x2many fields
// ---------------------------------------------------------------------------

patch(X2ManyField.prototype, {
    setup() {
        super.setup();
        onMounted(() => {
            if (
                this.props.record?.resModel === CIRCULAR_MODEL &&
                CIRCULAR_FIELDS.includes(this.props.name)
            ) {
                activeCircularFields.set(this.props.name, this);
            }
        });
        onWillUnmount(() => {
            if (activeCircularFields.get(this.props.name) === this) {
                activeCircularFields.delete(this.props.name);
            }
        });
    },
});

// ---------------------------------------------------------------------------
// Inject state into report action
// ---------------------------------------------------------------------------

patch(actionService, {
    start(env) {
        const manager         = super.start(...arguments);
        const originalDoAction = manager.doAction.bind(manager);

        manager.doAction = async (actionRequest, options = {}) => {
            let action = actionRequest;

            if (typeof actionRequest === "number" || typeof actionRequest === "string") {
                try {
                    action = await manager.loadAction(
                        actionRequest, options.additionalContext || {}
                    );
                } catch { action = actionRequest; }
            }

            if (
                action &&
                typeof action === "object" &&
                action.type === "ir.actions.report" &&
                (action.report_name || "").startsWith(REPORT_PREFIX)
            ) {
                const domains  = {};
                const groupBys = {};
                const folds    = {};

                for (const fieldName of CIRCULAR_FIELDS) {
                    const field = activeCircularFields.get(fieldName);
                    if (!field) continue;

                    const domain  = getDomain(field);
                    const groupBy = getGroupBy(field);

                    if (domain.length)  domains[fieldName]  = domain;
                    if (groupBy.length) groupBys[fieldName] = groupBy;

                    try {
                        const fold = captureFoldStateFromDom(field, fieldName);
                        if (fold !== null) folds[fieldName] = fold;
                    } catch {}
                }

                options = {
                    ...options,
                    additionalContext: {
                        ...(options.additionalContext || {}),
                        report_line_domain:  domains,
                        report_line_groupby: groupBys,
                        report_line_fold:    folds,
                        ...getMonetaryContext(env),
                    },
                };
            }

            return originalDoAction(action, options);
        };

        return manager;
    },
});