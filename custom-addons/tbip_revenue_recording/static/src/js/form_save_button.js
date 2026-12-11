/** @odoo-module **/
import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

export class FormSaveButton extends Component {
    static template = "revenue.FormSaveButton";
    static props = { ...standardWidgetProps };

    setup() {
        this.state = useState({ fieldDirty: false });
        // Same signal the cloud icon listens to (fires while typing)
        useBus(this.props.record.model.bus, "FIELD_IS_DIRTY", (ev) => {
            this.state.fieldDirty = ev.detail;
        });
    }

    get show() {
        return this.state.fieldDirty || this.props.record.dirty;
    }

    async onSave() {
        const saved = await this.props.record.save();   // commits the field being typed in, then saves
        if (saved) {
            this.state.fieldDirty = false;
        }
    }

    async onDiscard() {
        await this.props.record.discard();
        this.state.fieldDirty = false;
    }
}

registry.category("view_widgets").add("form_save_button", {
    component: FormSaveButton,
});