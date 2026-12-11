/** @odoo-module **/
// Copyright (C) Techno Brain Group
//
// Captures live fold/unfold + group-by state of the Revenue, Expenditure and
// Advance tabs of budget.instructions and injects it into the PDF report
// context (report_line_fold / report_line_groupby), keyed by O2M field name.
// Ported from tbip_budget_strategic_revenue_l2_pdf_report.
//
// Also sends the selected monetary display format (monetary_format:
// default/k/m/b) and syncs it to the hidden budget.instructions.monetary_format
// field of the printed record(s) in the background (never blocks printing).
//
// Notebook pages unmount when another tab is opened, so each tab's state is
// cached on patch / unmount and reused at print time for closed tabs.

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";
import { actionService } from "@web/webclient/actions/action_service";
import { onMounted, onPatched, onWillUnmount } from "@odoo/owl";

const INSTR_MODEL = "budget.instructions";
const INSTR_FIELDS = [
    "instruction_revenue_line_ids",
    "instruction_expenditure_line_ids",
    "instruction_advance_line_ids",
];
const REPORT_PREFIX = "tbip_budget_instructions_pdf_report.";

// ---------------------------------------------------------------------------
// Monetary display format (tbip_monetary_formatter service, event fallback)
// ---------------------------------------------------------------------------

const VALID_FORMATS = ["default", "k", "m", "b"];
let lastBroadcastFormat = null;

window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    if (VALID_FORMATS.includes(fmt)) lastBroadcastFormat = fmt;
});

function getMonetaryContext(env) {
    let format = lastBroadcastFormat || "default";
    try {
        const f = env?.services?.["monetary_formatter"]?.getFormat?.();
        if (VALID_FORMATS.includes(f)) format = f;
    } catch {}
    return { monetary_format: format };
}

/**
 * Sync the hidden budget.instructions.monetary_format field.
 * Fire-and-forget: never awaited, so it can't delay printing. The report
 * itself always gets the live format through the context.
 */
function syncMonetaryFormat(env, resIds, format) {
    const ids = (resIds || []).filter((id) => Number.isInteger(id) && id > 0);
    if (!env || !ids.length || !VALID_FORMATS.includes(format)) return;
    env.services.orm
        .call(INSTR_MODEL, "action_sync_monetary_format", [ids, format])
        .catch(() => {});
}

// Runs right before download, however the report was triggered
registry
    .category("ir.actions.report handlers")
    .add("tbip_budget_instructions_pdf_report_format_handler", async (action, options, env) => {
        if (
            action.report_type === "qweb-pdf" &&
            (action.report_name || "").startsWith(REPORT_PREFIX)
        ) {
            const monetaryCtx = getMonetaryContext(env);
            const ctx = action.context || {};
            syncMonetaryFormat(
                env,
                ctx.active_ids || (ctx.active_id ? [ctx.active_id] : []),
                monetaryCtx.monetary_format
            );
            action.context = { ...ctx, ...monetaryCtx };
        }
        return false;
    }, { sequence: 1 });

const activeFields = new Map();   // fieldName -> live X2ManyField
const cachedState = new Map();    // `${resId}:${fieldName}` -> { fold, groupBy }

//