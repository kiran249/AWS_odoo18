/** @odoo-module **/
// Copyright (C) Techno Brain Group
//
// Captures live fold/unfold + groupby state from all three year tabs of
// budget.strategic.recurrent.l2 and injects it into the PDF report context.
//
// Also sends the currently selected monetary display format
// (same approach as tbip_budget_plan_pdf_report/budget_plan_report_format.js):
//   monetary_format  -> default / k / m / b
// and keeps the hidden budget.strategic.recurrent.l2.monetary_format field in
// sync with the global dropdown (background call, never blocks printing).

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";
import { actionService } from "@web/webclient/actions/action_service";
import { onMounted, onWillUnmount } from "@odoo/owl";

const L2_MODEL  = "budget.strategic.recurrent.l2";
const L2_FIELDS = ["l2_line_ids", "l2_line_plus1_ids", "l2_line_plus2_ids"];
const REPORT_PREFIX = "tbip_budget_strategic_recurrent_l2_pdf_report.";

// Mounted L2 year-tab X2ManyFields (filled by the X2ManyField patch below).
const activeL2Fields = new Map();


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
 * Sync the hidden budget.strategic.recurrent.l2.monetary_format field.
 * Fire-and-forget: never awaited, so it can't delay printing. The report
 * itself always gets the live format through the context.
 */
function syncMonetaryFormat(env, resId, format) {
    if (!env || !Number.isInteger(resId) || resId <= 0) return;
    if (!VALID_FORMATS.includes(format)) return;
    env.services.orm
        .call(L2_MODEL, "action_sync_monetary_format", [[resId], format])
        .catch(() => {});
}

// Global dropdown changed → sync the open (saved) L2 record in background.
window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    if (!VALID_FORMATS.includes(fmt)) return;
    lastBroadcastFormat = fmt;
    // Any mounted year-tab field of the open L2 record gives us its id.
    const field = activeL2Fields.values().next().value;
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
    .add("tbip_budget_strategic_recurrent_l2_pdf_report_format_handler", async (action, options, env) => {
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
    return (
        document.querySelector(`.o_field_widget[name="${name}"], [name="${name}"].o_field_x2many`) ||
        null
    );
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
// Capture fold state
// ---------------------------------------------------------------------------

function captureFoldStateFromDom(field, fieldName) {
    const el = getFieldEl(field);
    if (!el) return null;
    const tbody = el.querySelector("tbody.o_list_values, tbody");
    if (!tbody) return null;

    const hasO2mGroups  = !!tbody.querySelector(":scope > tr.o2m_group_header");
    const hasOdooGroups = !!tbody.querySelector(":scope > tr.o_group_header");
    if (!hasO2mGroups && !hasOdooGroups) return null;

    const dpToRes = buildDpToResId(field, fieldName);
    const roots = [], stack = [];

    for (const row of tbody.querySelectorAll(":scope > tr")) {

        if (row.classList.contains("o2m_group_header")) {
            const depth    = parseInt(row.dataset.depth || "0", 10) || 0;
            const caret    = row.querySelector(".o2m_group_caret");
            const expanded = caret ? caret.textContent.trim() === "▼" : false;
            const labelEl  = row.querySelector(".o2m_group_name, .o_group_name, td");
            const label    = labelEl ? labelEl.textContent.trim().replace(/\s*\(\d+\)\s*$/, "").trim() : "";
            const node     = { ids: [], expanded, label, children: [] };
            while (stack.length > depth) stack.pop();
            (stack.length ? stack[stack.length - 1].children : roots).push(node);
            stack.push(node);

        } else if (row.classList.contains("o_group_header")) {
            const depth  = parseInt(row.dataset.groupLevel || row.dataset.depth || "0", 10) || 0;
            const toggle = row.querySelector(".o_toggle_fold, [aria-expanded]");
            let expanded = true;
            if (toggle) {
                if (toggle.getAttribute("aria-expanded") === "false") {
                    expanded = false;
                } else if (
                    toggle.classList.contains("fa-caret-right") ||
                    row.classList.contains("o_group_closed")
                ) {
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

        } else {
            // Data row — collect its resId into the current group
            const dpId = row.dataset.id;
            const resId = dpId ? (dpToRes.get(String(dpId)) || parseInt(dpId, 10) || null) : null;
            if (resId && stack.length) {
                stack[stack.length - 1].ids.push(resId);
            }
        }
    }

    return roots.length ? roots : null;
}

// ---------------------------------------------------------------------------
// Capture groupby from the field component
// ---------------------------------------------------------------------------

function captureGroupByFromField(field) {
    // tbip_one2many_searchable keeps the live SearchModel on the field.
    try {
        const groupBy = field?._searchModelRef?.groupBy;
        if (Array.isArray(groupBy) && groupBy.length) {
            return [...groupBy];
        }
    } catch {}
    try {
        const list = field.list || field.props?.value;
        const groupBy = list?.groupBy || list?.orderBy || [];
        return Array.isArray(groupBy) ? groupBy : [];
    } catch {
        return [];
    }
}

// ---------------------------------------------------------------------------
// Patch X2ManyField — register/deregister per (model, fieldName)
// ---------------------------------------------------------------------------

patch(X2ManyField.prototype, {
    setup() {
        super.setup(...arguments);

        const fieldName = this.props?.name;
        if (!fieldName || !L2_FIELDS.includes(fieldName)) return;

        // record.model is the RelationalModel instance (it has no _name);
        // the model name of the record is record.resModel.
        let modelName = "";
        try {
            modelName = this.props.record?.resModel || "";
        } catch {}
        if (modelName !== L2_MODEL) return;

        onMounted(() => {
            activeL2Fields.set(fieldName, this);
        });

        onWillUnmount(() => {
            if (activeL2Fields.get(fieldName) === this) {
                activeL2Fields.delete(fieldName);
            }
        });
    },
});

// ---------------------------------------------------------------------------
// Patch actionService.start — wrap the action manager's doAction and inject
// the live fold / group-by state before printing.
//
// actionService is only the service definition ({ dependencies, start }).
// The doAction that the Print menu calls is created inside start() and
// returned as part of the action manager, so it must be wrapped there
// (same pattern as the other tbip_*_pdf_report modules).
// ---------------------------------------------------------------------------

patch(actionService, {
    start(env) {
        const manager = super.start(...arguments);
        const originalDoAction = manager.doAction.bind(manager);

        manager.doAction = async (actionRequest, options = {}) => {
            let action = actionRequest;

            if (typeof actionRequest === "number" || typeof actionRequest === "string") {
                try {
                    action = await manager.loadAction(
                        actionRequest,
                        options.additionalContext || {}
                    );
                } catch {
                    action = actionRequest;
                }
            }

            try {
                if (
                    action &&
                    typeof action === "object" &&
                    action.type === "ir.actions.report" &&
                    (action.report_name || "").startsWith(REPORT_PREFIX)
                ) {
                    const foldMap    = {};
                    const groupbyMap = {};

                    for (const [fieldName, field] of activeL2Fields.entries()) {
                        const fold = captureFoldStateFromDom(field, fieldName);
                        if (fold !== null) foldMap[fieldName] = fold;

                        const gb = captureGroupByFromField(field);
                        if (gb.length) groupbyMap[fieldName] = gb;
                    }

                    options = {
                        ...options,
                        additionalContext: {
                            ...(options.additionalContext || {}),
                            report_line_fold:    foldMap,
                            report_line_groupby: groupbyMap,
                            ...getMonetaryContext(env),
                        },
                    };
                }
            } catch (e) {
                console.warn("[recurrent_l2_print_current_view] context injection error:", e);
            }

            return originalDoAction(action, options);
        };

        return manager;
    },
});