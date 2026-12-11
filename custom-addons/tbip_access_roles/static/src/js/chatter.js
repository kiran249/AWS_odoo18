/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { Chatter } from "@mail/chatter/web_portal/chatter";
import { session } from "@web/session";
import { onMounted } from "@odoo/owl";

const ChatterPatch = {
    setup() {
        super.setup(...arguments);

        // Hide chatter once on mount if the user's role disables it.
        // Switched from onRendered to onMounted: chatter re-renders many
        // times per save and we don't need to re-check restrictions then.
        onMounted(() => {
            const restrictions = session.access_role_restrictions;
            if (restrictions && restrictions.is_chatter && this.rootRef?.el) {
                this.rootRef.el.classList.add("d-none");
            }
        });
    },
};

patch(Chatter.prototype, ChatterPatch);