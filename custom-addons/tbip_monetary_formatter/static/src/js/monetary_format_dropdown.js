/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const FORMAT_OPTIONS = [
    { value: "default", label: "In (Default)" },
    { value: "k", label: "In K" },
    { value: "m", label: "In M" },
    { value: "b", label: "In B" },
];

export class MonetaryFormatDropdown extends Component {
    static template = "tbip_monetary_formatter.MonetaryFormatDropdown";
    static props = {};

    setup() {
        this.monetaryFormatter = useService("monetary_formatter");
        this.state = useState({
            open: false,
        });
        this.formatOptions = FORMAT_OPTIONS;
    }

    get currentFormat() {
        return this.monetaryFormatter.getFormat();
    }

    get currentLabel() {
        const opt = this.formatOptions.find(
            (o) => o.value === this.currentFormat
        );
        return opt ? opt.label : "In .$";
    }

    toggleDropdown() {
        this.state.open = !this.state.open;
    }

    selectFormat(value) {
        this.state.open = false;
        this.monetaryFormatter.setFormat(value);
    }
}

registry
    .category("systray")
    .add("tbip_monetary_formatter.MonetaryFormatDropdown", {
        Component: MonetaryFormatDropdown,
    });
