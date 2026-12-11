/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ActionMenus } from "@web/search/action_menus/action_menus";
import { session } from "@web/session";
import { useState } from "@odoo/owl";

patch(ActionMenus.prototype, {
    setup() {
        super.setup(...arguments);

        const restrictions = session.tbip_access_restrictions;
        let restrictedReportIds = [];
        let restrictedActionIds = [];

        if (restrictions && restrictions.models) {
            const forModel = restrictions.models.filter(
                (m) => m.model === this.props.resModel
            );
            restrictedReportIds = [
                ...new Set(forModel.flatMap((m) => m.report_ids || [])),
            ];
            restrictedActionIds = [
                ...new Set(forModel.flatMap((m) => m.action_ids || [])),
            ];
        }

        this.state = useState({
            restrictedReportIds,
            restrictedActionIds,
            printItems: [],
        });
    },

    async getActionItems(props) {
        let items = await super.getActionItems(props);
        const restrictions = session.tbip_access_restrictions;

        if (restrictions) {
            // Filter by restricted action IDs
            if (this.state.restrictedActionIds.length) {
                items = items.filter(
                    (item) =>
                        !this.state.restrictedActionIds.includes(
                            parseInt(item.key, 10)
                        )
                );
            }

            // Hide Export from Actions menu
            if (restrictions.hide_export) {
                items = items.filter(
                    (item) =>
                        !(
                            item.key === "export" ||
                            item.description === "Export" ||
                            item.label === "Export"
                        )
                );
            }

            // Hide Duplicate from Actions menu
            if (restrictions.hide_duplicate) {
                items = items.filter(
                    (item) =>
                        !(
                            item.key === "duplicate" ||
                            item.description === "Duplicate" ||
                            item.label === "Duplicate"
                        )
                );
            }

            // Hide Archive/Unarchive from Actions menu
            if (restrictions.hide_archive) {
                items = items.filter(
                    (item) =>
                        !(
                            item.key === "archive" ||
                            item.key === "unarchive" ||
                            item.description === "Archive" ||
                            item.description === "Unarchive" ||
                            item.label === "Archive" ||
                            item.label === "Unarchive"
                        )
                );
            }

            // Per-model checks
            if (restrictions.models) {
                const modelRestriction = restrictions.models.find(
                    (m) => m.model === this.props.resModel
                );
                if (modelRestriction) {
                    if (modelRestriction.is_hide_export) {
                        items = items.filter(
                            (item) =>
                                !(
                                    item.key === "export" ||
                                    item.description === "Export" ||
                                    item.label === "Export"
                                )
                        );
                    }
                    if (modelRestriction.is_hide_duplicate) {
                        items = items.filter(
                            (item) =>
                                !(
                                    item.key === "duplicate" ||
                                    item.description === "Duplicate" ||
                                    item.label === "Duplicate"
                                )
                        );
                    }
                    if (modelRestriction.is_hide_archive) {
                        items = items.filter(
                            (item) =>
                                !(
                                    item.key === "archive" ||
                                    item.key === "unarchive" ||
                                    item.description === "Archive" ||
                                    item.description === "Unarchive"
                                )
                        );
                    }
                }
            }
        }

        return items;
    },

    async loadAvailablePrintItems() {
        const printActions = await super.loadAvailablePrintItems();
        if (!this.state.restrictedReportIds.length) {
            return printActions;
        }
        return printActions.filter(
            (action) =>
                !this.state.restrictedReportIds.includes(
                    parseInt(action.key, 10)
                )
        );
    },
});