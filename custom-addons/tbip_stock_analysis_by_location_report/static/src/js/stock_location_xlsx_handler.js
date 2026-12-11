/** @odoo-module **/

import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";

/**
 * Report handler for the Stock Location XLSX report.
 * Only handles report_type 'tbip_stock_location_xlsx' so it never
 * intercepts XLSX reports of other modules.
 */
registry
    .category("ir.actions.report handlers")
    .add("tbip_stock_location_xlsx", async (action, options, env) => {
        if (action.report_type !== "tbip_stock_location_xlsx") {
            return false;
        }
        env.services.ui.block();
        try {
            await download({
                url: "/tbip_stock_location_report/xlsx",
                data: action.data,
            });
        } finally {
            env.services.ui.unblock();
        }
        return true;
    });
