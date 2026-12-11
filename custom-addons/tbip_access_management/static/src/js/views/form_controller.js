/** @odoo-module */

import { FormController } from "@web/views/form/form_controller";
import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.isArchiveEnable = true;

        const restrictions = session.tbip_access_restrictions;
        if (!restrictions) return;

        const modelRestriction = restrictions.models.find(
            (m) => m.model === this.props.resModel
        );

        if (modelRestriction?.is_hide_archive) {
            this.isArchiveEnable = false;
        }

        if (this.getStaticActionMenuItems) {
            const originalGetStaticActionMenuItems =
                this.getStaticActionMenuItems.bind(this);
            this.getStaticActionMenuItems = (...args) => {
                const items = originalGetStaticActionMenuItems(...args);
                if (!this.isArchiveEnable) {
                    delete items.archive;
                    delete items.unarchive;
                }
                // Global hide duplicate
                if (restrictions.hide_duplicate) {
                    delete items.duplicate;
                }
                // Per-model hide duplicate
                if (modelRestriction?.is_hide_duplicate) {
                    delete items.duplicate;
                }
                // Per-model hide delete
                if (modelRestriction?.is_hide_delete) {
                    delete items.delete;
                }
                return items;
            };
        }
    },
});
