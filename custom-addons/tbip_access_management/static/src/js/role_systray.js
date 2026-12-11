/** @odoo-module */

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

/**
 * Read-only systray badge showing the current user's (first) Access Role.
 * Data comes from session_info (ir.http) -> no RPC on load.
 */
export class AccessRoleSystray extends Component {
    static template = "tbip_access_management.AccessRoleSystray";
    static props = {};

    get role() {
        return session.tbip_access_role || false;
    }

    get tooltip() {
        const names = (this.role && this.role.all_names) || [];
        return names.length > 1
            ? `Access Roles: ${names.join(", ")}`
            : `Access Role: ${this.role.name}`;
    }
}

// Systray renders in reverse sequence order:
//   switch_company_menu = 1, user_menu (avatar) = 0
// so 0.5 places the role between company name and avatar.
registry.category("systray").add(
    "tbip_access_management.AccessRoleSystray",
    { Component: AccessRoleSystray },
    { sequence: 0.5 }
);
