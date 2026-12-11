/** @odoo-module **/

import { MonetaryField } from "@web/views/fields/monetary/monetary_field";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { onMounted, onWillUnmount, useState, useEffect } from "@odoo/owl";
import { formatFloat } from "@web/views/fields/formatters";

const FORMAT_DIVISORS = {
    default: { divisor: 1, suffix: "" },
    k: { divisor: 1000, suffix: "K" },
    m: { divisor: 1000000, suffix: "M" },
    b: { divisor: 1000000000, suffix: "B" },
};

patch(MonetaryField.prototype, {
    setup() {
        super.setup(...arguments);

        this.monetaryFormatter = useService("monetary_formatter");
        this._mfState = useState({
            format: this.monetaryFormatter.getFormat(),
            scaling: this.monetaryFormatter.getScaling(),
            decimalPlaces: this.monetaryFormatter.getDecimalPlaces(),
            isFocused: false,
        });

        this._onFormatChanged = (ev) => {
            this._mfState.format = ev.detail.format;
            if (ev.detail.scaling !== undefined) {
                this._mfState.scaling = ev.detail.scaling;
            }
            if (ev.detail.decimalPlaces !== undefined) {
                this._mfState.decimalPlaces = ev.detail.decimalPlaces;
            }
        };

        this._onFocus = () => {
            this._mfState.isFocused = true;
            const el = this.inputRef?.el;
            if (!el) return;
            const raw = this.props.record.data[this.props.name];
            const newValue = raw == null ? "" : formatFloat(raw, { digits: this.currencyDigits });
            el.value = newValue;
            this.state.value = newValue;  // ← updates the overlay span
            el.select();
        };

        this._onBlur = () => {
            this._mfState.isFocused = false;
            setTimeout(() => {
                const el = this.inputRef?.el;
                if (el && document.activeElement !== el) {
                    const formatted = this.formattedValue;
                    el.value = formatted;
                    this.state.value = formatted;  // ← restore span
                }
            }, 0);
        };
        onMounted(() => {
            window.addEventListener("monetary-format-changed", this._onFormatChanged);
            const el = this.inputRef?.el;
            if (el) {
                el.addEventListener("focus", this._onFocus);
                el.addEventListener("blur", this._onBlur);
            }
        });

        onWillUnmount(() => {
            window.removeEventListener("monetary-format-changed", this._onFormatChanged);
            const el = this.inputRef?.el;
            if (el) {
                el.removeEventListener("focus", this._onFocus);
                el.removeEventListener("blur", this._onBlur);
            }
        });
        useEffect(
            () => {
                if (!this.props.readonly && this.inputRef?.el) {
                    const raw = this.props.record.data[this.props.name];
                    const newValue = raw == null ? "" : formatFloat(raw, { digits: this.currencyDigits });
                    this.inputRef.el.value = newValue;
                    this.inputRef.el.select();
                }
            },
            () => [this.props.readonly]
        );
    },

    get formattedValue() {
        const format = this._mfState.format;
        const scaling = this._mfState.scaling;
        const decimals = this._mfState.decimalPlaces;
        const originalValue = super.formattedValue;

        // For editable fields: show raw value when focused (existing behavior),
        // show abbreviated when not focused.
        // In O2M, readonly flips automatically so this is handled.
        // In form view, readonly stays false, so we use a DOM focus check.
        if (!this.props.readonly) {
            const el = this.inputRef?.el;
            if (el && document.activeElement === el) {
                return originalValue;  // focused → raw, same as before
            }
            // Not focused → fall through to abbreviation logic below
        }

        // Abbreviation logic
        if (!format || format === "default") {
            return originalValue;
        }

        const rawValue = this.props.record.data[this.props.name] || 0;
        const formatInfo = FORMAT_DIVISORS[format];
        if (!formatInfo) {
            return originalValue;
        }

        // Threshold-Based: only abbreviate when the value reaches the unit.
        // Fixed Unit: always divide by the unit regardless of magnitude.
        if (scaling !== "fixed" && Math.abs(rawValue) < formatInfo.divisor) {
            return originalValue;
        }

        const divided = rawValue / formatInfo.divisor;
        const formatted = divided.toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });

        const symbol = originalValue.replace(/[\d,.\-\s\u00A0]/g, "").trim();

        return symbol ? `${formatted}${formatInfo.suffix} ${symbol}` : `${formatted}${formatInfo.suffix}`;
    }
});
