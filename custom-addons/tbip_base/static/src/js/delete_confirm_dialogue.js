import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { useService } from "@web/core/utils/hooks";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();
        this.dialogService = useService("dialog");
    },

    async onDeleteRecord(record) {
        if (!this.isX2Many) {
            // Regular (top-level) list view — keep default behavior
            return super.onDeleteRecord(record);
        }
        this.dialogService.add(ConfirmationDialog, {
            title: "Confirm Deletion",
            body: "Are you sure you want to delete this line?",
            confirm: () => super.onDeleteRecord(record),
            cancel: () => {},
        });
    },
});