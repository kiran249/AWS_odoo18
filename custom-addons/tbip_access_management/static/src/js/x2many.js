/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { session } from "@web/session";

patch(Many2XAutocomplete.prototype, {
    setup() {
        super.setup();

        const restrictions = session.tbip_access_restrictions;
        if (!restrictions) return;

        // Global hide create in M2O
        if (restrictions.hide_create_m2o) {
            this.props.quickCreate = null;
            if (this.props.activeActions) {
                this.props.activeActions.createEdit = false;
            }
            return;
        }

        // Per-model restrictions
        const modelRestriction = restrictions.models.find(
            (m) => m.model === this.props.resModel
        );
        if (!modelRestriction) return;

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
