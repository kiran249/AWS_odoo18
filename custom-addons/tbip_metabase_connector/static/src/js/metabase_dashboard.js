/** @odoo-module **/

import { Component, useState, onMounted, useRef } from "@odoo/owl";
import { registry } from "@web/core/registry";

/**
 * MetabaseDashboardView – client action that renders a Metabase dashboard
 * inside a full-height iframe embedded in the Odoo backend.
 */
class MetabaseDashboardView extends Component {
    static template = "tbip_metabase_connector.MetabaseDashboardView";

    setup() {
        this.state = useState({ loading: true, error: false });
        this.iframeRef = useRef("iframe");

        onMounted(() => {
            const iframe = this.iframeRef.el;
            if (iframe) {
                iframe.addEventListener("load", () => {
                    this.state.loading = false;
                });
                iframe.addEventListener("error", () => {
                    this.state.loading = false;
                    this.state.error = true;
                });
            }
        });
    }

    get embedUrl() {
        return this.props.action.params?.url || "";
    }

    get dashboardName() {
        return this.props.action.params?.dashboard_name || "Dashboard";
    }

    openInNewTab() {
        window.open(this.embedUrl, "_blank", "noopener,noreferrer");
    }
}

MetabaseDashboardView.props = {
    action: { type: Object },
    actionId: { type: Number, optional: true },
    className: { type: String, optional: true },
    globalState: { type: Object, optional: true },
    updateActionState: { type: Function, optional: true },
};

registry.category("actions").add("metabase_dashboard_view", MetabaseDashboardView);

export { MetabaseDashboardView };
