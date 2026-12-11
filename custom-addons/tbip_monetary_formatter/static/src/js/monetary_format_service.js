/** @odoo-module **/

import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { reactive } from "@odoo/owl";

const monetaryFormatService = {
    dependencies: [],
    async start() {
        const state = reactive({
            format: "default",
            scaling: "fixed",
            decimalPlaces: 2,
        });

        // Fetch the company currency's default format, scaling mode and decimals
        try {
            const result = await rpc("/monetary_formatter/get_default_format", {});
            state.format = result.format || "default";
            state.scaling = result.scaling || "fixed";
            state.decimalPlaces =
                result.decimal_places != null ? result.decimal_places : 2;
        } catch (e) {
            state.format = "default";
            state.scaling = "fixed";
            state.decimalPlaces = 2;
        }

        return {
            get state() {
                return state;
            },
            getFormat() {
                return state.format;
            },
            getScaling() {
                return state.scaling;
            },
            getDecimalPlaces() {
                return state.decimalPlaces;
            },
            setFormat(format) {
                state.format = format;
                window.dispatchEvent(
                    new CustomEvent("monetary-format-changed", {
                        detail: {
                            format,
                            scaling: state.scaling,
                            decimalPlaces: state.decimalPlaces,
                        },
                    })
                );
            },
        };
    },
};

registry.category("services").add("monetary_formatter", monetaryFormatService);
