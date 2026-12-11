/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ActionMenus } from "@web/search/action_menus/action_menus";
import { session } from "@web/session";
import { useState } from "@odoo/owl";

patch(ActionMenus.prototype, {
    setup() {
        super.setup(...arguments);

        // Compute restricted IDs once at setup from session data — no RPC.
        const restrictions = session.access_role_restrictions;
        let restrictedReportIds = [];
        let restrictedActionIds = [];

        if (restrictions) {
            const forModel = restrictions.models.filter(
                (m) => m.model === this.props.resModel
            );
            restrictedReportIds = [
                ...new Set(forModel.flatMap((m) => m.report_ids)),
            ];
            restrictedActionIds = [
                ...new Set(forModel.flatMap((m) => m.action_ids)),
            ];
        }

        this.state = useState({
            restrictedReportIds,
            restrictedActionIds,
            printItems: [],
        });
    },

    async getActionItems(props) {
        const originalActionItems = await super.getActionItems(props);
        if (!this.state.restrictedActionIds.length) {
            return originalActionItems;
        }
        return originalActionItems.filter(
            (item) =>
                !this.state.restrictedActionIds.includes(parseInt(item.key, 10))
        );
    },

    async loadAvailablePrintItems() {
        const printActions = await super.loadAvailablePrintItems();
        if (!this.state.restrictedReportIds.length) {
            return printActions;
        }
        return printActions.filter(
            (action) =>
                !this.state.restrictedReportIds.includes(parseInt(action.key, 10))
        );
    },
});