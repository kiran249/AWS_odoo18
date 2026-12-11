import {canPreview, showPreview} from "../../utils.esm";
import {BinaryField} from "@web/views/fields/binary/binary_field";
import {_t} from "@web/core/l10n/translation";
import {onMounted} from "@odoo/owl";
import {patch} from "@web/core/utils/patch";
import {sprintf} from "@web/core/utils/strings";
import {useService} from "@web/core/utils/hooks";

patch(BinaryField.prototype, {
    setup() {
        super.setup();
        this.orm = useService("orm");
        onMounted(this._preview_onMounted);
    },

    async _preview_onMounted() {
        if (this.props.record.resId) {
            var extension = await this.orm.call(
                "ir.attachment",
                "get_binary_extension",
                [
                    this.props.record.resModel,
                    this.props.record.evalContext.id,
                    this.props.name,
                    this.props.fileNameField,
                ]
            );
            if (canPreview(extension)) {
                this._renderPreviewButton(extension);
            }
        }
    },

    _renderPreviewButton(extension) {
        const root = this.__owl__.bdom.parentEl;
        const dl_button = root ? root.querySelector("button.fa-download") : null;
        if (!dl_button) return;
        const preview_button = document.createElement("button");
        preview_button.className = "btn btn-secondary fa fa-external-link";
        preview_button.setAttribute("data-tooltip", "Preview");
        preview_button.setAttribute("aria-label", "Preview");
        preview_button.setAttribute("data-extension", extension);
        dl_button.after(preview_button);
        preview_button.addEventListener("click", this._onPreview.bind(this));
    },

    _onPreview(event) {
        showPreview(
            null,
            sprintf(
                "/web/content?model=%s&field=%s&id=%s",
                this.props.record.resModel,
                this.props.name,
                this.props.record.resId
            ),
            event.currentTarget.getAttribute("data-extension"),
            sprintf(_t("Preview %s"), this.fileName),
            false,
            null
        );
        event.stopPropagation();
    },
});
