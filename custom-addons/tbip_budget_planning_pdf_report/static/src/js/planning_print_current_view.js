/** @odoo-module **/
// Copyright (C) Techno Brain Group
//
// Make the standard "Budget Planning Report" Print cog item respect the live
// search AND fold/unfold state of the searchable planning-lines x2many.
// ---------------------------------------------------------------------------
// The lines x2many gets its search bar + grouping from `tbip_one2many_searchable`,
// which patches X2ManyField and stores its live SearchModel on that instance as
// `this._searchModelRef` (we read `.domain` / `.groupBy`). It also renders the
// grouped tree straight into the DOM: one <tr class="o2m_group_header"> per group
// (carrying data-depth and a ▶/▼ caret that reflects collapsed/expanded), with the
// leaf <tr class="o_data_row"> rows nested underneath. All of that state lives only
// in the browser.
//
// A plain report launched from the Print cog renders server-side with no knowledge
// of it. So, WITHOUT touching tbip_one2many_searchable, we:
//   1. Track the currently-mounted planning-lines X2ManyField instance.
//   2. Read its live domain + group-by from the search model.
//   3. Reconstruct the current fold/unfold tree by reading the group-header rows
//      already in the DOM (depth + caret glyph), and resolve each data row's
//      datapoint id back to its database id via the field's own record list, so
//      the ids line up with the records the server groups on.
//   4. Inject all three into our report action's context as report_line_domain /
//      report_line_groupby / report_line_fold. The server (`_get_planning_lines_html`)
//      builds the hierarchy generically from those keys and renders collapsed groups
//      as header-only - nothing is hardcoded to Budget Type.
//
// One standard printer-icon Print item, now domain / group-by / fold aware; no
// changes to the searchable module and no extra client-action menu.
//
// Also sends the selected monetary display format (monetary_format:
// default/k/m/b) and keeps the hidden budget.planning.monetary_format field
// in sync with the global dropdown (background call, never blocks printing).
// ---------------------------------------------------------------------------

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";
import { actionService } from "@web/webclient/actions/action_service";
import { onMounted, onWillUnmount } from "@odoo/owl";

const PLANNING_MODEL = "budget.planning";
// Every searchable x2many on the planning form whose live search / group-by /
// fold state should reach the PDF, with the context keys it is sent under.
// planning_line_ids keeps its original keys (report_line_*).
const TRACKED_FIELDS = {
    planning_line_ids: {
        domain: "report_line_domain",
        groupby: "report_line_groupby",
        fold: "report_line_fold",
    },
    macro_indicator_line_ids: {
        domain: "report_macro_domain",
        groupby: "report_macro_groupby",
        fold: "report_macro_fold",
    },
};
// report_name of our report action (matches report/report.xml).
const REPORT_NAME = "tbip_budget_planning_pdf_report.budget_planning_pdf_report";

// Tracked X2ManyField instances currently on screen, keyed by field name.
// The searchable widget keeps the live SearchModel on each instance.
// (Notebook only mounts the open tab, so usually just one is present.)
const activeFields = new Map();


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
 * Sync the hidden budget.planning.monetary_format field.
 * Fire-and-forget: never awaited, so it can't delay printing. The report
 * itself always gets the live format through the context.
 */
function syncMonetaryFormat(env, resId, format) {
    if (!env || !Number.isInteger(resId) || resId <= 0) return;
    if (!VALID_FORMATS.includes(format)) return;
    env.services.orm
        .call(PLANNING_MODEL, "action_sync_monetary_format", [[resId], format])
        .catch(() => {});
}

// Global dropdown changed → sync the open (saved) Budget Planning in background.
window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    if (!VALID_FORMATS.includes(fmt)) return;
    lastBroadcastFormat = fmt;
    // Any mounted tracked x2many of the open record gives us its id and env.
    for (const field of activeFields.values()) {
        const resId = field?.props?.record?.resId;
        if (Number.isInteger(resId) && resId > 0) {
            syncMonetaryFormat(field.env, resId, fmt);
            return;
        }
    }
});


// Report handler: runs right before the report is downloaded, whichever way
// the report action was triggered (also when the planning lines widget is not
// mounted). sequence 1 so it runs before any other report handler that may
// take over the download (e.g. a PDF preview handler returning true).
// Only adds the monetary format key; every existing context key is kept.
registry
    .category("ir.actions.report handlers")
    .add("tbip_budget_planning_pdf_report_format_handler", async (action, options, env) => {
        if (
            action.report_type === "qweb-pdf" &&
            action.report_name === REPORT_NAME
        ) {
            action.context = {
                ...(action.context || {}),
                ...getMonetaryContext(env),
            };
        }
        return false;
    }, { sequence: 1 });


// -- Locate the planning field's DOM root -----------------------------------
// Decoupled from tbip_one2many_searchable internals: we find the field wrapper
// by its `name` attribute (falling back to the widget's own helper if present).
function getFieldEl(field) {
    const name = field.props.name;
    const byName = document.querySelector(
        `.o_field_widget[name="${name}"], [name="${name}"].o_field_x2many`
    );
    if (byName) {
        return byName;
    }
    try {
        if (typeof field._getWidgetEl === "function") {
            return field._getWidgetEl();
        }
    } catch {
        /* ignore */
    }
    return null;
}

// -- Map each rendered data row's datapoint id -> database id ---------------
// The searchable widget writes the datapoint id onto the row (data-id), so we
// translate through the field's own record list to get real DB ids. This keeps
// the fold ids in the same space the server groups on.
function buildDatapointToResId(field) {
    const map = new Map();
    try {
        const list = field.props.record.data[field.props.name];
        for (const rec of list?.records || []) {
            if (rec && rec.resId) {
                map.set(rec.id, rec.resId);
            }
        }
    } catch {
        /* ignore - fall back to numeric parsing below */
    }
    return map;
}

// -- Reconstruct the fold/unfold tree from the DOM --------------------------
// Returns a nested list, one entry per top-level group, each shaped:
//   { ids: [dbId, ...], expanded: Boolean, children: [ ...same... ] }
// Groups are identified server-side by their member record ids, so nothing
// depends on label text or ordering. Returns null when the list isn't grouped,
// in which case the report keeps its default (fully expanded) rendering.
function captureFoldStateFromDom(field) {
    const el = getFieldEl(field);
    if (!el) {
        return null;
    }

    const tbody = el.querySelector("tbody.o_list_values, tbody");
    if (!tbody) {
        return null;
    }

    const rows = tbody.querySelectorAll(":scope > tr");
    const hasGroups = tbody.querySelector(":scope > tr.o2m_group_header");
    if (!hasGroups) {
        // Not grouped -> let the server render its default view.
        return null;
    }

    const dpToRes = buildDatapointToResId(field);

    const roots = [];
    const stack = []; // open ancestor nodes, ordered by depth

    for (const row of rows) {
        if (row.classList.contains("o2m_group_header")) {
            const depth = parseInt(row.dataset.depth || "0", 10) || 0;
            const caret = row.querySelector(".o2m_group_caret");
            const expanded = caret ? caret.textContent.trim() === "\u25BC" : false;

            const node = { ids: [], expanded, children: [] };

            // Unwind to this header's parent (an ancestor at a shallower depth).
            while (stack.length > depth) {
                stack.pop();
            }
            if (stack.length) {
                stack[stack.length - 1].children.push(node);
            } else {
                roots.push(node);
            }
            stack.push(node);
        } else if (row.classList.contains("o_data_row")) {
            // A data row (visible or folded/hidden - both stay in the DOM) is a
            // member of every group currently open on the stack.
            const dpId = row.dataset.id;
            let resId = dpToRes.get(dpId);
            if (resId == null) {
                const parsed = parseInt(dpId, 10);
                if (!Number.isNaN(parsed)) {
                    resId = parsed;
                }
            }
            if (resId != null) {
                for (const ancestor of stack) {
                    ancestor.ids.push(resId);
                }
            }
        }
        // Any other row (e.g. the "Add a line" control) is ignored.
    }

    return roots;
}

// -- Live domain / group-by / fold of one tracked field, as context keys ----
function getFieldReportContext(field) {
    const keys = TRACKED_FIELDS[field.props.name];
    const sm = field._searchModelRef;
    let fold = null;
    try {
        fold = captureFoldStateFromDom(field);
    } catch {
        fold = null;
    }
    return {
        [keys.domain]: sm ? sm.domain || [] : [],
        [keys.groupby]: sm ? sm.groupBy || [] : [],
        [keys.fold]: fold,
    };
}

// -- 1. Track the active tracked x2many fields ------------------------------
patch(X2ManyField.prototype, {
    setup() {
        super.setup();
        onMounted(() => {
            if (
                this.props.record?.resModel === PLANNING_MODEL &&
                this.props.name in TRACKED_FIELDS
            ) {
                activeFields.set(this.props.name, this);
            }
        });
        onWillUnmount(() => {
            if (activeFields.get(this.props.name) === this) {
                activeFields.delete(this.props.name);
            }
        });
    },
});

// -- 2. Inject the live search + fold state into our report action ----------
patch(actionService, {
    start(env) {
        const manager = super.start(...arguments);
        const originalDoAction = manager.doAction.bind(manager);

        manager.doAction = async (actionRequest, options = {}) => {
            // Only do the extra work while a planning-lines search widget is on
            // screen; otherwise pass straight through untouched.
            if (activeFields.size) {
                let action = actionRequest;

                // The cog Print item calls doAction(actionId, ...); resolve it
                // so we can check report_name before deciding to inject.
                if (typeof actionRequest === "number" || typeof actionRequest === "string") {
                    try {
                        action = await manager.loadAction(
                            actionRequest,
                            options.additionalContext || {}
                        );
                    } catch {
                        action = actionRequest; // leave it alone on failure
                    }
                }

                if (
                    action &&
                    typeof action === "object" &&
                    action.type === "ir.actions.report" &&
                    action.report_name === REPORT_NAME
                ) {
                    // Domain + group-by + fold (read from the rendered DOM) of
                    // every tracked field on screen. Fold is null when a list
                    // isn't grouped -> server renders it fully expanded.
                    const liveCtx = {};
                    for (const field of activeFields.values()) {
                        Object.assign(liveCtx, getFieldReportContext(field));
                    }

                    options = {
                        ...options,
                        additionalContext: {
                            ...(options.additionalContext || {}),
                            ...liveCtx,
                            ...getMonetaryContext(env),
                        },
                    };
                }

                return originalDoAction(action, options);
            }

            // No tracked widget on screen (list view, other tab, ...):
            // still send the monetary format for this report.
            if (
                actionRequest &&
                typeof actionRequest === "object" &&
                actionRequest.type === "ir.actions.report" &&
                actionRequest.report_name === REPORT_NAME
            ) {
                options = {
                    ...options,
                    additionalContext: {
                        ...(options.additionalContext || {}),
                        ...getMonetaryContext(env),
                    },
                };
            }

            return originalDoAction(actionRequest, options);
        };

        return manager;
    },
});