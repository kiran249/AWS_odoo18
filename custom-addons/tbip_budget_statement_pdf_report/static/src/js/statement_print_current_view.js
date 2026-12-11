/** @odoo-module **/
// Copyright (C) Techno Brain Group
//
// Also sends the currently selected monetary display format
// (same approach as tbip_budget_plan_pdf_report/budget_plan_report_format.js):
//   monetary_format  -> default / k / m / b
// and keeps the hidden budget.statement.monetary_format field in sync with
// the global dropdown (background call, never blocks printing).

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";
import { actionService } from "@web/webclient/actions/action_service";
import { onMounted, onWillUnmount } from "@odoo/owl";

const STATEMENT_MODEL = "budget.statement";

const STATEMENT_FIELDS = [
    "revenue_line_ids",
    "expenditure_line_ids",
    "recurrent_expenditure_line_ids",
    "capital_expenditure_line_ids",
    "extra_budgetary_fund_line_ids",
    "extra_budgetary_fund_revenue_line_ids",
    "summary_line_ids",
    "general_line_ids",
    "additional_details_ids",
];

const REPORT_PREFIX = "tbip_budget_statement_pdf_report.";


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
 * Sync the hidden budget.statement.monetary_format field.
 * Fire-and-forget: never awaited, so it can't delay printing. The report
 * itself always gets the live format through the context.
 */
function syncMonetaryFormat(env, resId, format) {
    if (!env || !Number.isInteger(resId) || resId <= 0) return;
    if (!VALID_FORMATS.includes(format)) return;
    env.services.orm
        .call(STATEMENT_MODEL, "action_sync_monetary_format", [[resId], format])
        .catch(() => {});
}

// Global dropdown changed → sync the open (saved) Budget Statement in background.
window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    if (!VALID_FORMATS.includes(fmt)) return;
    lastBroadcastFormat = fmt;
    // A mounted line tab of the open record gives us its id and env.
    for (const fieldName of STATEMENT_FIELDS) {
        const field = getStatementField(fieldName);
        const resId = field?.props?.record?.resId;
        if (Number.isInteger(resId) && resId > 0) {
            syncMonetaryFormat(field.env, resId, fmt);
            return;
        }
    }
});


// Report handler: runs right before the report is downloaded, whichever way
// the report action was triggered. sequence 1 so it runs before any other
// report handler that may take over the download (e.g. a PDF preview handler
// returning true). Only adds the monetary format key; every existing context
// key is kept.
registry
    .category("ir.actions.report handlers")
    .add("tbip_budget_statement_pdf_report_format_handler", async (action, options, env) => {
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


// ===========================================================================
// IMPORTANT
// ===========================================================================
// A Budget Statement can contain multiple instances of the same x2many field.
// expenditure_line_ids is present in multiple notebook pages.
//
// Therefore DO NOT use:
//     Map<fieldName, field>
//
// because one occurrence overwrites another.
//
// We keep ALL mounted instances and select the correct widget when printing.
// ===========================================================================

const activeStatementFields = new Map();


// ---------------------------------------------------------------------------
// Field instance tracking
// ---------------------------------------------------------------------------

function registerStatementField(field) {
    const fieldName = field?.props?.name;

    if (
        !fieldName ||
        !STATEMENT_FIELDS.includes(fieldName)
    ) {
        return;
    }

    let instances =
        activeStatementFields.get(fieldName);

    if (!instances) {
        instances = new Set();
        activeStatementFields.set(
            fieldName,
            instances
        );
    }

    instances.add(field);
}


function unregisterStatementField(field) {
    const fieldName = field?.props?.name;

    if (!fieldName) {
        return;
    }

    const instances =
        activeStatementFields.get(fieldName);

    if (!instances) {
        return;
    }

    instances.delete(field);

    if (instances.size === 0) {
        activeStatementFields.delete(fieldName);
    }
}


// ---------------------------------------------------------------------------
// Get EXACT widget element belonging to this X2ManyField
// ---------------------------------------------------------------------------

function getWidgetEl(field) {

    if (!field) {
        return null;
    }

    // The tbip_one2many_searchable widget already exposes
    // the exact widget root through _getWidgetEl().
    try {

        if (
            typeof field._getWidgetEl === "function"
        ) {

            const el =
                field._getWidgetEl();

            if (el) {
                return el;
            }
        }

    } catch {}

    // Fallback to the root reference.
    try {

        const root =
            field.rootRef?.el;

        if (root) {

            return (
                root.closest(
                    ".o_field_one2many_searchable"
                )
                ||
                root.closest(
                    ".o_field_x2many"
                )
                ||
                root
            );
        }

    } catch {}

    return null;
}


// ---------------------------------------------------------------------------
// Check whether this widget belongs to the visible notebook page
// ---------------------------------------------------------------------------

function isWidgetVisible(field) {

    const el =
        getWidgetEl(field);

    if (!el) {
        return false;
    }

    if (el.offsetParent !== null) {
        return true;
    }

    return (
        el.getClientRects?.().length > 0
    );
}


// ---------------------------------------------------------------------------
// Get correct field instance
// ---------------------------------------------------------------------------

function getStatementField(fieldName) {

    const instances =
        activeStatementFields.get(fieldName);

    if (
        !instances ||
        instances.size === 0
    ) {
        return null;
    }

    // Prefer the widget belonging to the currently visible tab.
    for (const field of instances) {

        if (
            isWidgetVisible(field)
        ) {
            return field;
        }
    }

    // Fallback.
    // This is useful for fields which are rendered on a hidden notebook page
    // but still need their last group/fold state.
    for (const field of instances) {

        if (
            getWidgetEl(field)
        ) {
            return field;
        }
    }

    return null;
}


// ---------------------------------------------------------------------------
// Build datapoint-id -> database-id map
// ---------------------------------------------------------------------------

function buildDatapointToResId(
    field,
    fieldName
) {

    const map = new Map();

    try {

        const list =
            field
                ?.props
                ?.record
                ?.data
                ?.[fieldName];

        const records =
            list?.records || [];

        for (const record of records) {

            if (
                record?.id != null &&
                record?.resId != null
            ) {

                map.set(
                    String(record.id),
                    record.resId
                );
            }
        }

    } catch {}

    return map;
}


// ---------------------------------------------------------------------------
// Capture CURRENT fold / unfold state from the custom widget
// ---------------------------------------------------------------------------

function captureFoldStateFromDom(
    field,
    fieldName
) {

    const el =
        getWidgetEl(field);

    if (!el) {
        return null;
    }

    const tbody =
        el.querySelector(
            "tbody.o_list_values, tbody"
        );

    if (!tbody) {
        return null;
    }

    // tbip_one2many_searchable creates
    // <tr class="o2m_group_header">
    const headers =
        tbody.querySelectorAll(
            ":scope > tr.o2m_group_header"
        );

    if (!headers.length) {
        return null;
    }

    const datapointToResId =
        buildDatapointToResId(
            field,
            fieldName
        );

    const roots = [];
    const stack = [];

    // The custom widget does NOT remove child rows when a group is collapsed.
    // It hides them using style.display = "none".
    //
    // Therefore we can still collect their database IDs and associate them
    // with the collapsed group.
    for (
        const row of tbody.querySelectorAll(
            ":scope > tr"
        )
    ) {

        // ================================================================
        // Group Header
        // ================================================================

        if (
            row.classList.contains(
                "o2m_group_header"
            )
        ) {

            const depth =
                parseInt(
                    row.dataset.depth || "0",
                    10
                ) || 0;

            const caret =
                row.querySelector(
                    ".o2m_group_caret"
                );

            // Custom widget uses:
            //     ▶ = collapsed
            //     ▼ = expanded
            const expanded =
                caret
                    ? caret.textContent.trim() === "▼"
                    : true;

            // Most reliable group identifier:
            // the custom widget sets data-group-key = node.label
            let label =
                (
                    row.dataset.groupKey || ""
                ).trim();

            // Fallback.
            if (!label) {

                const labelEl =
                    row.querySelector(
                        ".o2m_group_name, " +
                        ".o_group_name, td"
                    );

                label =
                    labelEl
                        ? labelEl.textContent
                            .trim()
                            .replace(
                                /\s*\(\d+\)\s*$/,
                                ""
                            )
                            .trim()
                        : "";
            }

            const node = {
                ids: [],
                expanded,
                label,
                children: [],
            };

            while (
                stack.length > depth
            ) {
                stack.pop();
            }

            if (
                stack.length
            ) {

                stack[
                    stack.length - 1
                ].children.push(node);

            } else {

                roots.push(node);
            }

            stack.push(node);

            continue;
        }


        // ================================================================
        // Data row
        // ================================================================

        if (
            row.classList.contains(
                "o_data_row"
            )
        ) {

            const dataId =
                row.dataset.id;

            if (
                dataId == null
            ) {
                continue;
            }

            let resId =
                datapointToResId.get(
                    String(dataId)
                );

            // Safe fallback when data-id itself is a real DB id.
            if (
                resId == null
            ) {

                const numericId =
                    Number(dataId);

                const knownResIds =
                    new Set(
                        Array.from(
                            datapointToResId.values()
                        )
                    );

                if (
                    Number.isInteger(
                        numericId
                    ) &&
                    knownResIds.has(
                        numericId
                    )
                ) {

                    resId =
                        numericId;
                }
            }

            if (
                resId != null
            ) {

                // Add this row to all parent groups.
                //
                // Example:
                //
                // Organization
                //   Source of Fund
                //       Data Row
                //
                // The data row belongs to both groups.
                for (
                    const group of stack
                ) {

                    group.ids.push(
                        resId
                    );
                }
            }
        }
    }

    return (
        roots.length
            ? roots
            : null
    );
}


// ---------------------------------------------------------------------------
// Get SearchModel from custom widget
// ---------------------------------------------------------------------------

function getSearchModel(field) {

    // tbip_one2many_searchable stores the SearchModel here.
    return (
        field?._searchModelRef
        || null
    );
}


// ---------------------------------------------------------------------------
// Get current Group By
// ---------------------------------------------------------------------------

function getGroupBy(field) {

    try {

        const searchModel =
            getSearchModel(field);

        const groupBy =
            searchModel?.groupBy;

        if (
            Array.isArray(groupBy)
        ) {

            return [
                ...groupBy
            ];
        }

    } catch {}

    // Normal Odoo fallback.
    try {

        const groupBy =
            field
                ?.model
                ?.root
                ?.groupBy;

        if (
            Array.isArray(groupBy)
        ) {

            return [
                ...groupBy
            ];
        }

    } catch {}

    return [];
}


// ---------------------------------------------------------------------------
// Get current search Domain
// ---------------------------------------------------------------------------

function getDomain(field) {

    try {

        const searchModel =
            getSearchModel(field);

        const domain =
            searchModel?.domain;

        if (
            Array.isArray(domain)
        ) {

            return [
                ...domain
            ];
        }

    } catch {}

    // Normal Odoo fallback.
    try {

        const domain =
            field
                ?.model
                ?.root
                ?.domain;

        if (
            Array.isArray(domain)
        ) {

            return [
                ...domain
            ];
        }

    } catch {}

    return [];
}


// ---------------------------------------------------------------------------
// Track EVERY Statement X2Many instance
// ---------------------------------------------------------------------------

patch(
    X2ManyField.prototype,
    {

        setup() {

            super.setup();

            onMounted(() => {

                if (
                    this.props.record?.resModel ===
                        STATEMENT_MODEL
                    &&
                    STATEMENT_FIELDS.includes(
                        this.props.name
                    )
                ) {

                    registerStatementField(
                        this
                    );
                }
            });


            onWillUnmount(() => {

                unregisterStatementField(
                    this
                );
            });
        },
    }
);


// ---------------------------------------------------------------------------
// Inject current UI state into Statement PDF
// ---------------------------------------------------------------------------

patch(
    actionService,
    {

        start(env) {

            const manager =
                super.start(...arguments);

            const originalDoAction =
                manager.doAction.bind(
                    manager
                );


            manager.doAction =
                async (
                    actionRequest,
                    options = {}
                ) => {

                    let action =
                        actionRequest;


                    // ----------------------------------------------------
                    // Resolve action if required
                    // ----------------------------------------------------

                    if (
                        typeof actionRequest ===
                            "number"
                        ||
                        typeof actionRequest ===
                            "string"
                    ) {

                        try {

                            action =
                                await manager.loadAction(
                                    actionRequest,
                                    options.additionalContext
                                        || {}
                                );

                        } catch {

                            action =
                                actionRequest;
                        }
                    }


                    // ----------------------------------------------------
                    // Statement PDF
                    // ----------------------------------------------------

                    if (
                        action
                        &&
                        typeof action ===
                            "object"
                        &&
                        action.type ===
                            "ir.actions.report"
                        &&
                        (
                            action.report_name || ""
                        ).startsWith(
                            REPORT_PREFIX
                        )
                    ) {

                        const domains = {};
                        const groupBys = {};
                        const folds = {};


                        // ------------------------------------------------
                        // Read each statement field separately
                        // ------------------------------------------------

                        for (
                            const fieldName of
                                STATEMENT_FIELDS
                        ) {

                            const field =
                                getStatementField(
                                    fieldName
                                );

                            if (!field) {
                                continue;
                            }


                            // --------------------------------------------
                            // Current Search Domain
                            // --------------------------------------------

                            const domain =
                                getDomain(
                                    field
                                );

                            if (
                                domain.length
                            ) {

                                domains[
                                    fieldName
                                ] =
                                    domain;
                            }


                            // --------------------------------------------
                            // Current Group By
                            // --------------------------------------------

                            const groupBy =
                                getGroupBy(
                                    field
                                );

                            if (
                                groupBy.length
                            ) {

                                groupBys[
                                    fieldName
                                ] =
                                    groupBy;
                            }


                            // --------------------------------------------
                            // Current Fold / Unfold
                            // --------------------------------------------

                            try {

                                const fold =
                                    captureFoldStateFromDom(
                                        field,
                                        fieldName
                                    );

                                if (
                                    fold !== null
                                ) {

                                    folds[
                                        fieldName
                                    ] =
                                        fold;
                                }

                            } catch (
                                error
                            ) {

                                console.warn(
                                    "[budget_statement_pdf] " +
                                    "Could not capture fold state:",
                                    fieldName,
                                    error
                                );
                            }
                        }


                        // ------------------------------------------------
                        // Send state to Python report
                        // ------------------------------------------------

                        options = {

                            ...options,

                            additionalContext: {

                                ...(
                                    options
                                        .additionalContext
                                    || {}
                                ),

                                report_line_domain:
                                    domains,

                                report_line_groupby:
                                    groupBys,

                                report_line_fold:
                                    folds,

                                ...getMonetaryContext(env),
                            },
                        };
                    }


                    return originalDoAction(
                        action,
                        options
                    );
                };


            return manager;
        },
    }
);