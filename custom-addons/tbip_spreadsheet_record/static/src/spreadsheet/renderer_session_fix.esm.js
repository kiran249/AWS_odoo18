/* Copyright 2026 TechnoBrain Group
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Fix for spreadsheet_oca 18.0 (remove once fixed upstream in OCA/spreadsheet).
 *
 * The collaboration transport of SpreadsheetRenderer sends its messages with the
 * component's ORM (useService). When the editor is destroyed without going
 * through "beforeLeave" (e.g. a rendering error, or leaving while it loads), the
 * session is still joined: the debounced cursor message (Session._move) then
 * calls that ORM and raises "Uncaught Promise > Component is destroyed",
 * hiding the original error. The transport also keeps forwarding bus
 * notifications to dead sessions forever.
 *
 * This patch makes the transport use the ORM service itself (not bound to the
 * component), leaves the session when the editor is destroyed, and stops
 * delivering notifications once the session has been left.
 */
import {SpreadsheetRenderer} from "@tbip_spreadsheet/spreadsheet/bundle/spreadsheet_renderer.esm";
import {onWillDestroy} from "@odoo/owl";
import {patch} from "@web/core/utils/patch";

patch(SpreadsheetRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        const model = this.spreadsheet_model;
        const transport = model.config.transportService;
        this._recordSessionLeft = false;
        if (transport && transport.orm) {
            transport.orm = this.env.services.orm;
            const leave = transport.leave.bind(transport);
            transport.leave = (id) => {
                leave(id);
                // No more messages for a session that has been left
                transport._listener = () => {};
                transport.listeners = [];
            };
        }
        onWillDestroy(() => {
            if (this._recordSessionLeft) {
                return;
            }
            this._recordSessionLeft = true;
            model.leaveSession().catch(() => {
                // Best effort: the page may be unloading
            });
        });
    },

    async onSpreadsheetSaved() {
        // Upstream leaves the session here: nothing left to do on destroy
        this._recordSessionLeft = true;
        return super.onSpreadsheetSaved(...arguments);
    },
});