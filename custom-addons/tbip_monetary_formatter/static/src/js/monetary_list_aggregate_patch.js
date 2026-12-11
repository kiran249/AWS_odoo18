/** @odoo-module **/

import { ListRenderer } from "@web/views/list/list_renderer";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { onMounted, onWillUnmount, useState } from "@odoo/owl";

const FORMAT_DIVISORS = {
    default: { divisor: 1, suffix: "" },
    k: { divisor: 1000, suffix: "K" },
    m: { divisor: 1000000, suffix: "M" },
    b: { divisor: 1000000000, suffix: "B" },
};

/**
 * Abbreviate a formatted monetary string.
 * scaling "threshold": only abbreviate when raw value reaches the unit.
 * scaling "fixed": always divide by the unit.
 * Returns the abbreviated string or null if no abbreviation applies.
 */
function abbreviateMonetary(rawValue, originalFormatted, formatInfo, scaling, decimals) {
    if (!formatInfo || formatInfo.divisor === 1) return null;
    if (scaling !== "fixed" && Math.abs(rawValue) < formatInfo.divisor) return null;

    const divided = rawValue / formatInfo.divisor;
    const formatted = divided.toLocaleString(undefined, {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
    });

    // Extract symbol from the original formatted string
    const stripped = originalFormatted.replace(/[\d,.\-\s\u00A0]/g, "").trim();
    const symbol = stripped || "";
    if (!symbol) {
        return `${formatted}${formatInfo.suffix}`;
    }

    // Always place currency symbol at the end, after the K/M/B suffix
    return `${formatted}${formatInfo.suffix} ${symbol}`;
}

patch(ListRenderer.prototype, {
    setup() {
        super.setup(...arguments);

        this.monetaryFormatter = useService("monetary_formatter");
        this._mfAggState = useState({
            format: this.monetaryFormatter.getFormat(),
            scaling: this.monetaryFormatter.getScaling(),
            decimalPlaces: this.monetaryFormatter.getDecimalPlaces(),
        });

        this._onAggFormatChanged = (ev) => {
            this._mfAggState.format = ev.detail.format;
            if (ev.detail.scaling !== undefined) {
                this._mfAggState.scaling = ev.detail.scaling;
            }
            if (ev.detail.decimalPlaces !== undefined) {
                this._mfAggState.decimalPlaces = ev.detail.decimalPlaces;
            }
        };

        onMounted(() => {
            window.addEventListener(
                "monetary-format-changed",
                this._onAggFormatChanged
            );
        });

        onWillUnmount(() => {
            window.removeEventListener(
                "monetary-format-changed",
                this._onAggFormatChanged
            );
        });
    },

    /**
     * Override the aggregates getter to post-process monetary values.
     */
    get aggregates() {
        const result = super.aggregates;
        const format = this._mfAggState.format;
        const scaling = this._mfAggState.scaling;
        const decimals = this._mfAggState.decimalPlaces;
        if (!format || format === "default") return result;

        const formatInfo = FORMAT_DIVISORS[format];
        if (!formatInfo) return result;

        for (const column of this.allColumns) {
            if (column.type !== "field") continue;
            const fieldName = column.name;
            if (!result[fieldName] || result[fieldName].value === "—") continue;

            const field = this.fields[fieldName];
            const isMonetary =
                field?.type === "monetary" ||
                column.widget === "monetary";
            if (!isMonetary) continue;

            // Recompute raw aggregate value from records/selection
            let values;
            if (this.props.list.selection && this.props.list.selection.length) {
                values = this.props.list.selection.map((r) => r.data);
            } else if (this.props.list.isGrouped) {
                values = this.props.list.groups.map((g) => g.aggregates);
            } else {
                values = this.props.list.records.map((r) => r.data);
            }

            const fieldValues = values
                .map((v) => v[fieldName])
                .filter((v) => v || v === 0);
            if (!fieldValues.length) continue;

            const { attrs } = column;
            const func =
                (attrs.sum && "sum") ||
                (attrs.avg && "avg") ||
                (attrs.max && "max") ||
                (attrs.min && "min");
            if (!func) continue;

            let rawValue = 0;
            if (func === "max") rawValue = Math.max(-Infinity, ...fieldValues);
            else if (func === "min") rawValue = Math.min(Infinity, ...fieldValues);
            else if (func === "avg")
                rawValue = fieldValues.reduce((a, b) => a + b) / fieldValues.length;
            else if (func === "sum")
                rawValue = fieldValues.reduce((a, b) => a + b);

            const abbreviated = abbreviateMonetary(
                rawValue,
                String(result[fieldName].value),
                formatInfo,
                scaling,
                decimals
            );
            if (abbreviated) {
                result[fieldName] = {
                    ...result[fieldName],
                    value: abbreviated,
                };
            }
        }
        return result;
    },

    /**
     * Override formatAggregateValue for grouped list footers.
     */
    formatAggregateValue(group, column) {
        const originalResult = super.formatAggregateValue(group, column);

        const format = this._mfAggState.format;
        const scaling = this._mfAggState.scaling;
        const decimals = this._mfAggState.decimalPlaces;
        if (!format || format === "default") return originalResult;

        const formatInfo = FORMAT_DIVISORS[format];
        if (!formatInfo) return originalResult;

        const field = this.props.list.fields[column.name];
        const isMonetary =
            field?.type === "monetary" || column.widget === "monetary";
        if (!isMonetary) return originalResult;

        const rawValue = group.aggregates[column.name];
        if (rawValue === undefined || rawValue === null) return originalResult;

        const abbreviated = abbreviateMonetary(
            rawValue,
            String(originalResult),
            formatInfo,
            scaling,
            decimals
        );
        return abbreviated || originalResult;
    },
});
