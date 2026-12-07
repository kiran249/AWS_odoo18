/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Component, onWillStart, useState } from "@odoo/owl";

class MetabaseDashboardViewer extends Component {
    static template = "tbip_metabase_api.DashboardViewer";

    setup() {
        this.state = useState({
            loading: true,
            dashboards: [],
            activeDashboardId: null,
            activeUrl: null,
        });

        onWillStart(async () => {
            await this.loadDashboards();
        });
    }

    async loadDashboards() {
        try {
            this.state.dashboards = (await rpc("/metabase/dashboards", {})) || [];

            if (this.state.dashboards.length > 0) {
                this.selectDashboard(this.state.dashboards[0].id);
            }
        } catch (e) {
            console.error("Failed to load dashboards:", e);
            this.state.dashboards = [];
        }
        this.state.loading = false;
    }

    selectDashboard(dashboardId) {
        const dash = this.state.dashboards.find(d => d.id === dashboardId);
        if (dash) {
            this.state.activeDashboardId = dash.id;
            this.state.activeUrl = dash.url;
        }
    }
}

registry.category("actions").add("metabase_dashboard_viewer", MetabaseDashboardViewer);
