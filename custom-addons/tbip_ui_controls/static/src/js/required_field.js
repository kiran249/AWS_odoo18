/** @odoo-module **/

import { FormLabel } from "@web/views/form/form_label";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";

let cache = {
    marker: null,
    color: null,
};

console.log("✅ Required Marker JS LOADED");

patch(FormLabel.prototype, {
    setup() {
        super.setup();
        this.orm = useService("orm");

        // default values
        this.requiredMarker = "";
        this.requiredColor = "red";

        this.loadConfig();
    },

    async loadConfig() {
        if (!cache.config) {
        cache.config = await this.orm.call(
            "res.users",
            "get_mandatory_field_config",
            []
            );
        }

        this.requiredMarker = cache.config.marker || "";
        this.requiredColor = cache.config.color || "red";

        //FORCE UI UPDATE
        this.render();
    },
});
