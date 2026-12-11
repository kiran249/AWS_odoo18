/** @odoo-module **/
import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { usePopover } from "@web/core/popover/popover_hook";
import { formatCurrency } from "@web/core/currency";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const accountCache = new Map(); // id -> {id, code, name}

const fmt = (n) =>
    (Number(n) || 0).toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });

async function loadAccounts(orm, ids) {
    const missing = ids.filter((id) => !accountCache.has(id));
    if (missing.length) {
        const recs = await orm.read("account.account", missing, ["code", "name"]);
        for (const r of recs) {
            accountCache.set(r.id, r);
        }
    }
}

class PayrollComponentsPopover extends Component {
    static template = "tbip_payroll_import.PayrollComponentsPopover";
    static props = ["rows", "editable", "onChange", "close"];

    setup() {
        this.state = useState({ rows: this.props.rows.map((r) => ({ ...r })) });
    }
    get total() {
        return this.state.rows.reduce((t, r) => t + (parseFloat(r.amount) || 0), 0);
    }
    fmt(n) {
        return fmt(n);
    }
    onChange(row, ev) {
        row.amount = parseFloat(ev.target.value) || 0;
        this.props.onChange(this.state.rows);
    }
}

export class PayrollComponentsField extends Component {
    static template = "tbip_payroll_import.PayrollComponentsField";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.popover = usePopover(PayrollComponentsPopover, {
            position: "bottom-start",
            popoverClass: "o_payroll_components_popover",
        });
    }

    get data() {
        return this.props.record.data;
    }
    get amounts() {
        return this.data.component_json || {};
    }
    get editable() {
        return this.data.parent_state === "draft";
    }
    get formattedTotal() {
        const cur = this.data.currency_id;
        const currencyId = Array.isArray(cur) ? cur[0] : cur && (cur.id ?? cur.resId);
        const value = this.data[this.props.name] || 0;
        try {
            return formatCurrency(value, currencyId);
        } catch {
            return fmt(value);
        }
    }
    get allowedIds() {
        const list = this.data.allowed_account_ids;
        return (
            list?.currentIds ||
            list?.resIds ||
            (list?.records || []).map((r) => r.resId) ||
            []
        );
    }

    async openPopover(ev) {
        const target = ev.currentTarget;
        const ids = this.allowedIds;
        await loadAccounts(this.orm, ids);
        const rows = ids
            .map((id) => accountCache.get(id))
            .filter(Boolean)
            .sort((a, b) => (a.code || "").localeCompare(b.code || ""))
            .map((a) => ({
                id: a.id,
                label: `${a.code} ${a.name}`,
                amount: this.amounts[a.id] || 0,
            }));
        this.popover.open(target, {
            rows,
            editable: this.editable,
            onChange: (r) => this.save(r),
        });
    }

    save(rows) {
        const value = {};
        for (const r of rows) {
            if (r.amount) {
                value[String(r.id)] = r.amount;
            }
        }
        this.props.record.update({ component_json: value });
    }
}

registry.category("fields").add("payroll_components", {
    component: PayrollComponentsField,
    supportedTypes: ["monetary", "float"],
});