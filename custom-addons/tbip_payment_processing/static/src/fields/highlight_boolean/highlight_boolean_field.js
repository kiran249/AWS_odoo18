/** @odoo-module **/
import { registry } from "@web/core/registry";
import { BooleanField, booleanField } from "@web/views/fields/boolean/boolean_field";

export class HighlightBooleanField extends BooleanField {
    static template = "tbip_payment_processing.HighlightBooleanField";

    get value() {
        return this.props.record.data[this.props.name];
    }

    get isLocked() {
        const record = this.props.record;
        // Row not yet activated in an editable list → readonly only because
        // it's not in edit mode, NOT because of a real lock. Allow the click.
        if (record.mode === "readonly") {
            return false;
        }
        // In edit mode, props.readonly now reflects a real readonly modifier.
        return this.props.readonly;
    }

    onClick() {
        if (this.isLocked) {
            return;
        }
        this.props.record.update({ [this.props.name]: !this.value });
    }
}

export const highlightBooleanField = {
    ...booleanField,
    component: HighlightBooleanField,
};

registry.category("fields").add("highlight_boolean", highlightBooleanField);