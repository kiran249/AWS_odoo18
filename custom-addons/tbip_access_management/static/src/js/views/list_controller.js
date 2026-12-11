/** @odoo-module */

import { ListController } from "@web/views/list/list_controller";
import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);

        const restrictions = session.tbip_access_restrictions;
        if (!restrictions) return;

        // Global flags
        if (restrictions.hide_export) {
            this.isExportEnable = false;
        }
        if (restrictions.hide_archive) {
            this.archiveEnabled = false;
        }

        // Per-model flags
        if (!restrictions.models) return;
        const modelRestriction = restrictions.models.find(
            (m) => m.model === this.props.resModel
        );
        if (!modelRestriction) return;

        if (modelRestriction.is_hide_export) {
            this.isExportEnable = false;
        }
        if (modelRestriction.is_hide_archive) {
            this.archiveEnabled = false;
        }
    },
});