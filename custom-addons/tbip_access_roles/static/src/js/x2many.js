/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { session } from "@web/session";

patch(Many2XAutocomplete.prototype, {
    setup() {
        super.setup();

        // Apply restrictions once at setup from session — no RPC, no keystroke handler.
        const restrictions = session.access_role_restrictions;
        if (!restrictions) {
            return;
        }
        const modelRestriction = restrictions.models.find(
            (m) => m.model === this.props.resModel
        );
        if (!modelRestriction) {
            return;
        }
        if (modelRestriction.is_hide_create) {
            this.props.quickCreate = null;
            if (this.props.activeActions) {
                this.props.activeActions.createEdit = false;
            }
        }
        if (modelRestriction.is_model_readonly && this.props.activeActions) {
            this.props.activeActions.createEdit = false;
        }
    },
});