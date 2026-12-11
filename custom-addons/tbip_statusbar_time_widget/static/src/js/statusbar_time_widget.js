/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component } from "@odoo/owl";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class StatusbarTimeField extends Component {
    static template = "tbip_statusbar_time_widget.StatusbarTimeField";
    static props = {
        ...standardFieldProps,
        readonly: { type: Boolean, optional: true },  // ← add this
    };

    get selection() {
        return this.props.record.fields[this.props.name].selection || [];
    }

    get currentValue() {
        return this.props.record.data[this.props.name];
    }

    get isDisabled() {
        return this.props.readonly ?? this.props.record.isReadonly(this.props.name);
    }

    get duration() {
        return this.props.record.data.duration_in_state || "";
    }
    get isDisabled() {
        const fieldInfo = this.props.record.activeFields?.[this.props.name];
        return (
            this.props.readonly ||
            this.props.record.isReadonly?.(this.props.name) ||
            fieldInfo?.readonly ||
            false
        );
    }

    async selectItem(value) {
        if (this.isDisabled || value === this.currentValue) return;
        await this.props.record.update({ [this.props.name]: value });
    }
}

registry.category("fields").add("statusbar_time", {
    component: StatusbarTimeField,
    supportedTypes: ["selection"],
});