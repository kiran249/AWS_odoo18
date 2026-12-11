/**
 * Relabel the "sale" state on sale.order statusbars based on
 * monetisation_type. Purely a client-side label swap: keys, storage,
 * domains, and other modules are unaffected.
 *
 * Falls through untouched when:
 *   - record isn't a sale.order or field isn't `state`
 *   - monetisation_type isn't loaded on the view or has no value
 *   - monetisation_type has an unmapped value
 */
import { patch } from "@web/core/utils/patch";
import { StatusBarField } from "@web/views/fields/statusbar/statusbar_field";
import { _t } from "@web/core/l10n/translation";

const SALE_LABEL_BY_TYPE = Object.freeze({
    lease: _t("Lease"),
    rental: _t("Rental"),
    sale: _t("Sale"),
});

patch(StatusBarField.prototype, {
    getAllItems() {
        const items = super.getAllItems();
        const record = this.props?.record;

        if (
            !record ||
            record.resModel !== "sale.order" ||
            this.props.name !== "state" ||
            !Array.isArray(items)
        ) {
            return items;
        }

        const data = record.data || {};
        if (!("monetisation_type" in data)) {
            return items;
        }

        const newLabel = SALE_LABEL_BY_TYPE[data.monetisation_type];
        if (!newLabel) {
            return items;
        }

        return items.map((item) =>
            item?.value === "sale" ? { ...item, label: newLabel } : item
        );
    },
});