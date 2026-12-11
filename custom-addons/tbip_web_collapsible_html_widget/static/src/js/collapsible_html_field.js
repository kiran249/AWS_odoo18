/** @odoo-module **/

import { HtmlField, htmlField } from "@html_editor/fields/html_field";
import { useState, useRef, onMounted, onPatched, onWillUpdateProps } from "@odoo/owl";
import { registry } from "@web/core/registry";

const COLLAPSED_HEIGHT_PX = 120;

export class CollapsibleHtmlField extends HtmlField {
    static template = "web_collapsible_html_field.CollapsibleHtmlField";

    setup() {
        super.setup();
        this.collapse = useState({ isCollapsed: true, overflows: false });
        this.wrapperRef = useRef("bsCollapsibleWrapper");

        onWillUpdateProps((nextProps) => {
            if (nextProps.record.resId !== this.props.record.resId) {
                this.collapse.isCollapsed = true;
            }
        });

        const checkOverflow = () => {
            const el = this.wrapperRef.el;
            if (!el) return;  // safely handles whichever branch is not rendered

            const hadClass = el.classList.contains("bs-collapsed");
            el.classList.remove("bs-collapsed");
            this.collapse.overflows = el.scrollHeight > COLLAPSED_HEIGHT_PX;
            if (hadClass) {
                el.classList.add("bs-collapsed");
            }
        };

        onMounted(checkOverflow);
        onPatched(checkOverflow);
    }

    toggleCollapse() {
        this.collapse.isCollapsed = !this.collapse.isCollapsed;
    }
}

export const collapsibleHtmlField = {
    ...htmlField,
    component: CollapsibleHtmlField,
};

registry.category("fields").add("collapsible_html", collapsibleHtmlField);