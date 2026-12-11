/** @odoo-module **/
// Copyright (C) Techno Brain Group
//
// Asset Registry PDF: send the live state of the Asset Registry list
// (search domain, group-by, fold/unfold state, ticked rows) to the PDF.
// Same idea as revenue_shortfall_print_current_view.js, but for the main
// list view of asset.asset instead of one2many tabs.
//
// Also sends the selected monetary display format and scaling:
//   monetary_format  -> default / k / m / b
//   monetary_scaling -> fixed / threshold

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { ListController } from "@web/views/list/list_controller";
import { onMounted, onWillUnmount } from "@odoo/owl";

const ASSET_MODEL = "asset.asset";
const REPORT_NAME = "tbip_asset_registry_pdf_report.asset_registry_pdf_report";

// ===========================================================================
// Monetary display format (tbip_monetary_formatter service)
// ===========================================================================

const VALID_FORMATS = ["default", "k", "m", "b"];
const VALID_SCALINGS = ["fixed", "threshold"];

let lastBroadcastFormat = null;
let lastBroadcastScaling = null;

window.addEventListener("monetary-format-changed", (ev) => {
    const fmt = ev.detail?.format;
    const sc = ev.detail?.scaling;
    if (VALID_FORMATS.includes(fmt)) {
        lastBroadcastFormat = fmt;
    }
    if (VALID_SCALINGS.includes(sc)) {
        lastBroadcastScaling = sc;
    }
});

function getMonetaryContext(env) {
    let format = lastBroadcastFormat || "default";
    let scaling = lastBroadcastScaling || "fixed";
    try {
        const svc = env?.services?.["monetary_formatter"];
        const f = svc?.getFormat?.();
        const s = svc?.getScaling?.();
        if (VALID_FORMATS.includes(f)) {
            format = f;
        }
        if (VALID_SCALINGS.includes(s)) {
            scaling = s;
        }
    } catch {}
    return { monetary_format: format, monetary_scaling: scaling };
}

// ===========================================================================
// Track the mounted Asset Registry list controller(s)
// ===========================================================================

const activeAssetLists = new Set();

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.props.resModel !== ASSET_MODEL) {
            return;
        }
        onMounted(() => activeAssetLists.add(this));
        onWillUnmount(() => activeAssetLists.delete(this));
    },
});

function isVisible(controller) {
    const el = controller.rootRef?.el;
    return !!el && (el.offsetParent !== null || el.getClientRects?.().length > 0);
}

function getActiveAssetList() {
    let fallback = null;
    for (const controller of activeAssetLists) {
        if (isVisible(controller)) {
            return controller;
        }
        fallback = controller;
    }
    return fallback;
}

// ===========================================================================
// Capture list state
// ===========================================================================

function getRecordIds(list) {
    if (!list) {
        return [];
    }
    if (Array.isArray(list.groups)) {
        return list.groups.flatMap((g) => (g.isFolded ? [] : getRecordIds(g.list)));
    }
    return (list.records || [])
        .map((r) => r.resId)
        .filter((id) => Number.isInteger(id));
}

function captureGroups(groups) {
    return (groups || []).map((group) => {
        const expanded = !group.isFolded;
        const subList = group.list;
        return {
            label: String(group.displayName ?? group.value ?? "").trim(),
            expanded,
            ids: expanded ? getRecordIds(subList) : [],
            children:
                expanded && Array.isArray(subList?.groups)
                    ? captureGroups(subList.groups)
                    : [],
        };
    });
}

function captureListState(controller) {
    const root = controller?.model?.root;
    if (!root) {
        return null;
    }
    const state = {
        domain: Array.isArray(root.domain) ? [...root.domain] : [],
        group_by: Array.isArray(root.groupBy) ? [...root.groupBy] : [],
        fold: null,
        selected_ids: [],
        domain_selected: !!root.isDomainSelected,
    };
    try {
        if (state.group_by.length && Array.isArray(root.groups)) {
            state.fold = captureGroups(root.groups);
        }
    } catch (error) {
        console.warn("[asset_registry_pdf] Could not capture fold state:", error);
    }
    try {
        state.selected_ids = (root.selection || [])
            .map((r) => r.resId)
            .filter((id) => Number.isInteger(id));
    } catch {}
    return state;
}

// ===========================================================================
// Report handler: runs right before the PDF is downloaded, whichever way it
// was triggered (header button, Print menu). Existing context keys are kept.
// ===========================================================================

registry
    .category("ir.actions.report handlers")
    .add("tbip_asset_registry_pdf_report_handler", async (action, options, env) => {
        if (action.report_type === "qweb-pdf" && action.report_name === REPORT_NAME) {
            const context = {
                ...(action.context || {}),
                ...getMonetaryContext(env),
            };
            const controller = getActiveAssetList();
            const state = controller ? captureListState(controller) : null;
            if (state) {
                context.asset_registry_state = state;
            } else {
                delete context.asset_registry_state;
            }
            action.context = context;
        }
        return false;
    });
