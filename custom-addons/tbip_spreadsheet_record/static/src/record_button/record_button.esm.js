/* Copyright 2026 TechnoBrain Group
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import {Component, onWillStart, onWillUpdateProps, useState} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {standardWidgetProps} from "@web/views/widgets/standard_widget_props";
import {useService} from "@web/core/utils/hooks";

/**
 * "Spreadsheets" smart button injected in the button box of the form views of
 * the models enabled in Settings. Shows how many spreadsheets are linked to the
 * record; opens the only one, creates the first one, or lists them.
 */
export class SpreadsheetRecordButton extends Component {
    static template = "tbip_spreadsheet_record.SpreadsheetRecordButton";
    static props = {...standardWidgetProps};

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({count: 0, loading: false});
        onWillStart(() => this.loadCount(this.props.record));
        onWillUpdateProps((next) => {
            if (next.record.resId !== this.props.record.resId) {
                return this.loadCount(next.record);
            }
        });
    }

    async loadCount(record) {
        if (!record.resId) {
            this.state.count = 0;
            return;
        }
        try {
            const info = await this.orm.call(
                "spreadsheet.spreadsheet",
                "get_record_spreadsheet_info",
                [record.resModel, record.resId]
            );
            this.state.count = info.count;
        } catch {
            // Missing rights on the record: keep the button harmless
            this.state.count = 0;
        }
    }

    async onClick() {
        if (this.state.loading) {
            return;
        }
        const record = this.props.record;
        this.state.loading = true;
        try {
            // A spreadsheet can only be linked to a saved record
            if (!(await record.save())) {
                return;
            }
            const action = await this.orm.call(
                "spreadsheet.spreadsheet",
                "action_open_record_spreadsheets",
                [record.resModel, record.resId]
            );
            await this.action.doAction(action);
        } finally {
            this.state.loading = false;
        }
    }
}

registry.category("view_widgets").add("spreadsheet_record_button", {
    component: SpreadsheetRecordButton,
});