/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { Chatter } from "@mail/chatter/web_portal/chatter";
import { session } from "@web/session";
import { onMounted, onPatched } from "@odoo/owl";

patch(Chatter.prototype, {
    setup() {
        super.setup(...arguments);

        const applyRestrictions = () => {
            const restrictions = session.tbip_access_restrictions;
            if (!restrictions) return;
            if (!this.rootRef?.el) return;

            const root = this.rootRef.el;

            // Global chatter hide
            if (restrictions.is_chatter) {
                root.classList.add("d-none");
                return;
            }

            // Per-model chatter hide
            const resModel = this.props?.threadModel || this.props?.resModel;
            if (resModel && restrictions.models) {
                const modelRestriction = restrictions.models.find(
                    (m) => m.model === resModel
                );
                if (modelRestriction?.is_hide_chatter) {
                    root.classList.add("d-none");
                    return;
                }
            }

            // Hide Send Message button — Odoo 18 uses data-action or specific classes
            if (restrictions.hide_send_message) {
                // Try multiple selectors for Odoo 18 compatibility
                const sendSelectors = [
                    'button[data-action="open-message-form"]',
                    '.o-mail-Chatter-sendMessage',
                    'button.o-mail-Chatter-sendMessage',
                    '[name="open-message-form"]',
                ];
                sendSelectors.forEach(sel => {
                    root.querySelectorAll(sel).forEach(el => {
                        el.style.display = 'none';
                    });
                });
                // Fallback: hide by text content
                root.querySelectorAll('button').forEach(btn => {
                    if (btn.textContent?.trim() === 'Send message') {
                        btn.style.display = 'none';
                    }
                });
            }

            // Hide Log Note button
            if (restrictions.hide_log_note) {
                const logSelectors = [
                    'button[data-action="open-note-form"]',
                    '.o-mail-Chatter-logNote',
                    'button.o-mail-Chatter-logNote',
                    '[name="open-note-form"]',
                ];
                logSelectors.forEach(sel => {
                    root.querySelectorAll(sel).forEach(el => {
                        el.style.display = 'none';
                    });
                });
                root.querySelectorAll('button').forEach(btn => {
                    if (btn.textContent?.trim() === 'Log note') {
                        btn.style.display = 'none';
                    }
                });
            }

            // Hide Schedule Activity button
            if (restrictions.hide_activities) {
                const actSelectors = [
                    'button[data-action="schedule-activity"]',
                    '.o-mail-Chatter-scheduleActivity',
                    'button.o-mail-Chatter-scheduleActivity',
                    '[name="schedule-activity"]',
                ];
                actSelectors.forEach(sel => {
                    root.querySelectorAll(sel).forEach(el => {
                        el.style.display = 'none';
                    });
                });
                root.querySelectorAll('button').forEach(btn => {
                    if (btn.textContent?.trim() === 'Activities') {
                        btn.style.display = 'none';
                    }
                });
            }
        };

        onMounted(applyRestrictions);
        onPatched(applyRestrictions);
    },
});