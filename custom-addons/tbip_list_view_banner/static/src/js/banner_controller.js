/** @odoo-module **/

import { Component, useState, onWillStart, useChildSubEnv } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { FileUploadListRenderer } from "@account/views/file_upload_list/file_upload_list_renderer";
import { AccountMoveListRenderer } from "@account/views/account_move_list/account_move_list_renderer";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { FileUploadKanbanRenderer } from "@account/views/file_upload_kanban/file_upload_kanban_renderer";

// ═════════════════════════════════════════════════════════════
// Banner Component
// ═════════════════════════════════════════════════════════════

export class ListViewBanner extends Component {
    static template = "tbip_list_view_banner.Banner";
    static props = {
        banner: { type: Object },
        currentModel: { type: String },
        onAction: { type: Function },
        onSwitchView: { type: Function, optional: true },
    };

    setup() {
        // Access searchModel from env — same approach as tbip_list_view_dashboard.
        // Used only for 'filter' action type buttons.
        // Has no effect on 'list' or 'form' type buttons (budget, other models).
        this.searchModel = this.env.searchModel;
        this._bannerGroupId = undefined; // tracks active banner filter group
    }

    getBannerStyle(banner) {
        const styles = [
            `--banner-primary: ${banner.primary_color || "#4C6FD4"}`,
            `--banner-secondary: ${banner.secondary_color || "#6B8DE8"}`
        ];
        if (banner.banner_image) {
            styles.push(`background-image: url('${banner.banner_image}')`);
            styles.push(`background-size: cover`);
            styles.push(`background-position: center`);
        }
        return styles.join("; ");
    }

    getButtonStyle(btn) {
        const parts = [];
        if (btn.button_bg && btn.button_bg !== "rgba(255,255,255,0.18)") {
            parts.push(`background: ${btn.button_bg}`);
        }
        if (btn.button_color && btn.button_color !== "#FFFFFF") {
            parts.push(`color: ${btn.button_color}`);
        }
        return parts.join("; ");
    }

    // Format the summed amount for display, e.g. "12,736 LAK".
    // Grouped thousands, no decimals (matches the banner summary style).
    formatAmount(btn) {
        const val = Number(btn.amount_total) || 0;
        let num;
        try {
            num = new Intl.NumberFormat(undefined, {
                maximumFractionDigits: 0,
            }).format(Math.round(val));
        } catch {
            num = String(Math.round(val));
        }
        return btn.currency_label ? `${num} ${btn.currency_label}` : num;
    }

    // Apply the button's domain as an in-place filter on the CURRENT view
    // using the shared search model. No navigation, no new breadcrumb.
    _applyInPlaceFilter(btn) {
        if (!this.searchModel) {
            return;
        }
        let domain = [];
        try {
            if (Array.isArray(btn.action.domain)) {
                domain = btn.action.domain;
            } else if (
                typeof btn.action.domain === "string" &&
                btn.action.domain !== "[]"
            ) {
                const jsonStr = btn.action.domain
                    .replace(/\(/g, "[")
                    .replace(/\)/g, "]")
                    .replace(/'/g, '"');
                domain = JSON.parse(jsonStr);
            }
        } catch { domain = []; }

        // Remove the previous banner filter group if any (toggle behaviour)
        if (this._bannerGroupId !== undefined) {
            this.searchModel.deactivateGroup(this._bannerGroupId);
            this._bannerGroupId = undefined;
        }

        if (domain.length) {
            const groupId = this.searchModel.nextGroupId;
            this.searchModel.createNewFilters([{
                description: btn.name,
                domain: domain,
            }]);
            this._bannerGroupId = groupId;
        }
    }

    onButtonClick(btn) {
        const act = btn.action || {};
        const type = act.type || "list";

        // ── 'filter' → pure in-place filter, keep the current view type ──
        if (type === "filter") {
            this._applyInPlaceFilter(btn);
            return;
        }

        // ── Same-model 'list' / 'kanban' → STAY on this page ────────────
        // Filter the records in place under the banner, and switch the
        // current view type (e.g. show them as kanban). No new page.
        const sameModel = act.model && act.model === this.props.currentModel;
        if (sameModel && (type === "list" || type === "kanban")) {
            this._applyInPlaceFilter(btn);
            const currentViewType = this.env.config && this.env.config.viewType;
            if (this.props.onSwitchView && type !== currentViewType) {
                this.props.onSwitchView(type);
            }
            return;
        }

        // ── Different model, or form view → open an action (navigation) ──
        if (this.props?.onAction) {
            this.props.onAction(btn);
        }
    }
}

// ═════════════════════════════════════════════════════════════
// Shared banner loader — used by BOTH the List and Kanban
// controller patches so the two views behave identically.
//
// viewType ('list' | 'kanban') is sent to the backend so a banner
// can be scoped to one view type of the SAME action (e.g. one
// banner on the list view of Bill Processing, a different banner
// on its kanban view).
// ═════════════════════════════════════════════════════════════

async function _loadBanners(ctrl, viewType) {
    const model = ctrl.props.resModel;
    if (!model) return;
    ctrl._bannerState.currentModel = model;

    // Mirror default_X → X so domain widget field names work
    // e.g. default_move_type → move_type for account.move views
    const actionCtx = ctrl.props.context || {};
    const visibilityCtx = { ...actionCtx };
    for (const key of Object.keys(actionCtx)) {
        if (key.startsWith("default_")) {
            const fieldKey = key.slice("default_".length);
            if (!(fieldKey in visibilityCtx)) {
                visibilityCtx[fieldKey] = actionCtx[key];
            }
        }
    }

    // Current action/list domain — scopes the visibility-domain entailment
    // check to the records THIS view shows.
    let actionDomain = [];
    try {
        if (Array.isArray(ctrl.props.domain)) {
            actionDomain = ctrl.props.domain;
        }
    } catch { actionDomain = []; }

    // Current window action id — pins a banner to a specific action.
    // Stays stable when toggling list ↔ kanban within one action.
    let actionId = false;
    try {
        actionId =
            (ctrl.env.config && ctrl.env.config.actionId) ||
            (ctrl.props.context && ctrl.props.context.params &&
                ctrl.props.context.params.action) ||
            false;
    } catch { actionId = false; }

    try {
        const result = await ctrl._bannerOrm.call(
            "list.view.banner.config",
            "get_banner_for_model",
            [model, actionDomain, actionId, viewType],
            { context: visibilityCtx }
        );
        ctrl._bannerState.banners = Array.isArray(result) ? result : [];
    } catch {
        ctrl._bannerState.banners = [];
    }
}

function _setupBannerController(ctrl, viewType) {
    // Hooks below must run during the controller's setup() call stack.
    ctrl._bannerActionService = useService("action");
    ctrl._bannerOrm = useService("orm");
    ctrl._bannerState = useState({ banners: [], currentModel: "" });

    useChildSubEnv({
        listViewBanners: ctrl._bannerState,
        handleBannerAction: (btn) => _handleBannerAction(ctrl, btn),
        // In-place view switch (list ↔ kanban) within the SAME action —
        // keeps the breadcrumb, so no new page opens.
        switchBannerView: (viewType) => {
            try {
                ctrl._bannerActionService.switchView(viewType);
            } catch {
                // action has no such view type — ignore
            }
        },
    });

    onWillStart(async () => {
        const vt = viewType ||
            (ctrl.env.config && ctrl.env.config.viewType) || "list";
        await _loadBanners(ctrl, vt);
    });
}

// ═════════════════════════════════════════════════════════════
// LIST controller patch.
//
// AccountMoveListController → FileUploadListController → ListController
// FileUploadListController has NO setup(), and we patch ListController
// only, so setup runs EXACTLY ONCE for every list controller including
// all account subclasses via the super chain.
//
// Do NOT add separate patches on FileUploadListController or
// AccountMoveListController — that causes a double banner.
// ═════════════════════════════════════════════════════════════

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        const vt = (this.env.config && this.env.config.viewType) || "list";
        _setupBannerController(this, vt);
    },
});

// ═════════════════════════════════════════════════════════════
// KANBAN controller patch — mirrors the list side so the SAME
// action's kanban view also gets a banner.
// ═════════════════════════════════════════════════════════════

patch(KanbanController.prototype, {
    setup() {
        super.setup(...arguments);
        const vt = (this.env.config && this.env.config.viewType) || "kanban";
        _setupBannerController(this, vt);
    },
});

// ═════════════════════════════════════════════════════════════
// Action handler — only called for 'list' and 'form' types.
// 'filter' type is handled directly in ListViewBanner.onButtonClick
// using searchModel, so it never reaches here.
// ═════════════════════════════════════════════════════════════

async function _handleBannerAction(ctrl, btn) {
    const action = btn.action;
    if (!action) return;

    let domain = [];
    let context = {};

    try {
        if (Array.isArray(action.domain)) {
            domain = action.domain;
        } else if (typeof action.domain === "string" && action.domain !== "[]") {
            const jsonStr = action.domain
                .replace(/\(/g, "[").replace(/\)/g, "]").replace(/'/g, '"');
            domain = JSON.parse(jsonStr);
        }
    } catch { domain = []; }

    try {
        if (typeof action.context === "object" && action.context !== null) {
            context = action.context;
        } else {
            context = JSON.parse(action.context || "{}");
        }
    } catch { context = {}; }

    const viewMode = action.type || "list";

    // ── Open list view ────────────────────────────────────────
    if (viewMode === "list") {
        await ctrl._bannerActionService.doAction({
            type: "ir.actions.act_window",
            name: btn.name,
            res_model: action.model,
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain,
            context,
        });
        return;
    }

    // ── Open kanban view ──────────────────────────────────────
    if (viewMode === "kanban") {
        await ctrl._bannerActionService.doAction({
            type: "ir.actions.act_window",
            name: btn.name,
            res_model: action.model,
            views: [[false, "kanban"], [false, "list"], [false, "form"]],
            target: "current",
            domain,
            context,
        });
        return;
    }

    // ── Open form view ────────────────────────────────────────
    if (viewMode === "form") {
        const records = await ctrl._bannerOrm.searchRead(
            action.model, domain, ["id"], { limit: 1 }
        );
        if (records.length) {
            await ctrl._bannerActionService.doAction({
                type: "ir.actions.act_window",
                name: btn.name,
                res_model: action.model,
                res_id: records[0].id,
                views: [[false, "form"]],
                target: "current",
                context,
            });
        } else {
            await ctrl._bannerActionService.doAction({
                type: "ir.actions.act_window",
                name: btn.name,
                res_model: action.model,
                views: [[false, "list"], [false, "form"]],
                target: "current",
                domain,
                context,
            });
        }
    }
}

// ═════════════════════════════════════════════════════════════
// Register ListViewBanner in ALL renderer component trees.
//
// OWL template extensions on web.ListRenderer propagate to primary
// copies, but `static components` do NOT inherit — each class has
// its own static property. So we must register ListViewBanner in
// every renderer that will render the banner template.
// ═════════════════════════════════════════════════════════════

ListRenderer.components = {
    ...ListRenderer.components,
    ListViewBanner,
};

FileUploadListRenderer.components = {
    ...FileUploadListRenderer.components,
    ListViewBanner,
};

AccountMoveListRenderer.components = {
    ...AccountMoveListRenderer.components,
    ListViewBanner,
};

// Kanban renderer — so the same action's kanban view renders the banner too.
KanbanRenderer.components = {
    ...KanbanRenderer.components,
    ListViewBanner,
};

// account.move kanban uses FileUploadKanbanRenderer (a PRIMARY copy of
// web.KanbanRenderer). It snapshots KanbanRenderer.components before this
// module loads, so ListViewBanner must be registered here too — otherwise
// OWL throws "Cannot find the definition of component ListViewBanner".
FileUploadKanbanRenderer.components = {
    ...FileUploadKanbanRenderer.components,
    ListViewBanner,
};