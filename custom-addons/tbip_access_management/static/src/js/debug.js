/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { LoadingIndicator } from "@web/webclient/loading_indicator/loading_indicator";
import { router } from "@web/core/browser/router";
import { session } from "@web/session";

patch(LoadingIndicator.prototype, {
    setup() {
        // Read restriction synchronously from session — no RPC, no onWillStart.
        if (odoo.debug) {
            const restrictions = session.tbip_access_restrictions;
            if (restrictions && restrictions.is_debug) {
                alert(
                    "You are not allowed to enter debug mode. Please contact Administration."
                );
                router.pushState({ debug: 0 }, { reload: true });
            }
        }
        super.setup();
    },
});
