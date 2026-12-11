/** @odoo-module **/

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { onMounted, onWillUnmount } from "@odoo/owl";
import { actionService } from "@web/webclient/actions/action_service";
import { BudgetMatrixWidget } from "@tbip_budget_plan/components/budget_matrix/budget_matrix";

/**
 * Budget Plan PDF report JS handler.
 *
 * Uses the same pattern as tbip_budget_circular_pdf_report:
 *   patch(BudgetMatrixWidget.prototype) → track the live component instance
 *   via onMounted/onWillUnmount, then read ui.collapsed at print time.
 *
 * Injects into report context:
 *   matrix_collapsed_ids — row IDs where ui.collapsed[id] === true
 *   monetary_format      — K / M / B / default
 */

const BUDGET_PLAN_REPORT = "tbip_budget_plan_pdf_report.budget_plan_pdf_report";
const VALID_FORMATS      = ["default", "k", "m", "b"];

// ── Track the mounted BudgetMatrixWidget instance ────────────────────────────

let activeBudgetMatrix = null;

patch(BudgetMatrixWidget.prototype, {
    setup() {
        super.setup();
        onMounted(() => {
            activeBudgetMatrix = this;
        });
        onWillUnmount(() => {
            if (activeBudgetMatrix === this) {
                activeBudgetMatrix = null;
            }
        });
    },
});

// ── Read collapse state from the tracked instance ────────────────────────────

function getCollapsedRowIds() {
    if (!activeBudgetMatrix) return [];
    const collapsed = activeBudgetMatrix.ui?.collapsed;
    if (!collapsed || typeof collapsed !== "object") return [];
    return Object.entries(collapsed)
        .filter(([, v]) => v === true)
        .map(([k]) => parseInt(k, 10))
        .filter((n) => !isNaN(n));
}

// ── Monetary format ──────────────────────────────────────────────────────────

let lastBroadcastFormat = null;

function getCurrentMonetaryFormat(env) {
    try {
        const svc = env.services["monetary_formatter"];
        if (svc && typeof svc.getFormat === "function") {
            const f = svc.getFormat();
            if (VALID_FORMATS.includes(f)) return f;
        }
    } catch {}
    return lastBroadcastFormat || "default";
}

/**
 * Sync the hidden budget.plan.monetary_format field.
 * Fire-and-forget: never awaited, so it can't delay printing. The report
 * itself always gets the live format through the context.
 */
function syncMonetaryFormat(env, resIds, format) {
    const ids = (resIds || []).filter((id) => Number.isInteger(id) && id > 0);
    if (!env || !ids.length || !VALID_FORMATS.includes(format)) return;
    env.services.orm
        .call("budget.plan", "action_sync_monetary_format", [ids, format])
        .catch(() => {});
}

// Global dropdown changed → sync the open (saved) Budget Plan in background.
window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    if (!VALID_FORMATS.includes(fmt)) return;
    lastBroadcastFormat = fmt;
    const resId = activeBudgetMatrix?.props?.record?.resId;
    if (resId) {
        syncMonetaryFormat(activeBudgetMatrix.env, [resId], fmt);
    }
});

// ── Report action handler (monetary format via registry) ─────────────────────

registry
    .category("ir.actions.report handlers")
    .add("tbip_budget_plan_pdf_report_format_handler", async (action, options, env) => {
        if (
            action.report_type === "qweb-pdf" &&
            action.report_name === BUDGET_PLAN_REPORT
        ) {
            action.context = {
                ...(action.context || {}),
                monetary_format: getCurrentMonetaryFormat(env),
            };
        }
        return false;
    });

// ── Patch actionService to inject collapsed ids ───────────────────────────────

patch(actionService, {
    start(env) {
        const manager          = super.start(...arguments);
        const originalDoAction = manager.doAction.bind(manager);

        manager.doAction = async (actionRequest, options = {}) => {
            let action = actionRequest;

            if (
                typeof actionRequest === "number" ||
                typeof actionRequest === "string"
            ) {
                try {
                    action = await manager.loadAction(
                        actionRequest,
                        options.additionalContext || {}
                    );
                } catch { action = actionRequest; }
            }

            if (
                action &&
                typeof action === "object" &&
                action.type === "ir.actions.report" &&
                (action.report_name || "").startsWith("tbip_budget_plan_pdf_report.")
            ) {
                options = {
                    ...options,
                    additionalContext: {
                        ...(options.additionalContext || {}),
                        matrix_collapsed_ids: getCollapsedRowIds(),
                        monetary_format:      getCurrentMonetaryFormat(env),
                    },
                };
            }

            return originalDoAction(action, options);
        };

        return manager;
    },
});