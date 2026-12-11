import { FormController } from "@web/views/form/form_controller";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { onWillUnmount, onMounted } from "@odoo/owl";

patch(FormController.prototype, {
    setup() {
        super.setup();
        
        this.busService = useService("bus_service");
        this._isAlive = false;

        onMounted(() => {
            this._isAlive = true;
        });
        
        onWillUnmount(() => {
            this._isAlive = false;
        });
        
        this.busService.subscribe("record.updated", (payload) => {
            this._onRecordUpdated(payload);
        });
    },

    async _onRecordUpdated(payload) {
        if (!this._isAlive) {
            return;
        }
        
        if (payload.model === this.props.resModel && payload.res_id === this.props.resId) {
            if (!this.model || !this.model.root) {
                return;
            }
            
            try {
                await this.model.root.load();                
                if (this._isAlive && this.render) {
                    this.render(true);
                }
            } catch (error) {
                if (!error.message?.includes('destroyed')) {
                    console.error('Error reloading record:', error);
                }
            }
        }
    },
});