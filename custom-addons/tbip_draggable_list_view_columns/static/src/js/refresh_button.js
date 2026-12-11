/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useService } from "@web/core/utils/hooks";


class RefreshCogItem extends Component {
    static template = "tbip_draggable_list_view_columns.RefreshCogItem";
    static components = { DropdownItem };

    setup() {
        this.action = useService("action");
    }

    onClickRefresh() {
        // Get the current model from the action service.
        const currentAction = this.env.services.action.currentController;
        const resModel = currentAction?.props?.resModel
            || currentAction?.action?.res_model;

        if (!resModel) {
            return;
        }

        // Clear all localStorage keys for this model.
        const prefix = `dynamic_list_view:${resModel}.`;
        const keysToRemove = [];
        for (let i = 0; i < localStorage.length; i++) {
            const key = localStorage.key(i);
            if (key && key.startsWith(prefix)) {
                keysToRemove.push(key);
            }
        }
        keysToRemove.forEach(key => localStorage.removeItem(key));

        // Reload the view to apply default order.
        window.location.reload();
    }
}

registry.category("cogMenu").add("refresh-cog-item", {
    Component: RefreshCogItem,
    groupNumber: 10,
});