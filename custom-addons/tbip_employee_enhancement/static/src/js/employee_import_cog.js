/** @odoo-module **/
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";

const cogMenuRegistry = registry.category("cogMenu");

const isEmployeeListOrKanban = (env) =>
    env.searchModel?.resModel === "hr.employee" &&
    ["list", "kanban"].includes(env.config.viewType);

// ---- Download template ----
export class EmployeeDownloadTemplateCogItem extends Component {
    static template = "tbip_employee_enhancement.EmployeeDownloadTemplateCogItem";
    static components = { DropdownItem };
    static props = {};

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
    }

  async onSelected() {
    window.location.href = "/employee/template/download";
}
}

// ---- Import wizard ----
export class EmployeeImportCogItem extends Component {
    static template = "tbip_employee_enhancement.EmployeeImportCogItem";
    static components = { DropdownItem };
    static props = {};

    setup() {
        this.action = useService("action");
    }

    onSelected() {
        this.action.doAction("tbip_employee_enhancement.action_employee_import_wizard");
    }
}

cogMenuRegistry.add(
    "employee-download-template",
    {
        Component: EmployeeDownloadTemplateCogItem,
        groupNumber: 4,
        isDisplayed: isEmployeeListOrKanban,
    },
    { sequence: 4 }   // lower number = shown first
);

cogMenuRegistry.add(
    "employee-import-master-data",
    {
        Component: EmployeeImportCogItem,
        groupNumber: 4,
        isDisplayed: isEmployeeListOrKanban,
    },
    { sequence: 5 }
);