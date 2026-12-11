/** @odoo-module **/
import { registry } from "@web/core/registry";
import { browser } from "@web/core/browser/browser";
import { rpc } from "@web/core/network/rpc";

const activityKey = "odoo_last_activity";
const THROTTLE_MS = 60000;

export const sessionTimeoutService = {
    async start(env) {
        let activityTimer = null;
        let lastPing = 0;

        const logoutUser = async () => {
            const logoutUrl = await rpc('/fetch_logout_url', {}).catch(() => '/web/session/logout');
            window.location.href = logoutUrl;
        };

        const updateTimer = (timeoutDatetime) => {
            if (activityTimer) clearTimeout(activityTimer);
            // Convert Odoo datetime → JS Date (UTC safe)
            const sessionEndUTC = new Date(timeoutDatetime.replace(' ', 'T') + 'Z');
            const remainingMs = sessionEndUTC.getTime() - Date.now();

            if (remainingMs <= 0) {
                logoutUser();
            } else {
                activityTimer = setTimeout(logoutUser, remainingMs);
            }
        };

        const resetInactivityTimer = async (ev) => {
            const now = Date.now();
            // Reduce to ping the server on every mouse movement
            if (now - lastPing < THROTTLE_MS) return;

            lastPing = now;
            try {
                const result = await rpc('/session_timeout', {});
                if (result.session_timeout_datetime) {
                    browser.localStorage.setItem(activityKey, result.session_timeout_datetime);
                    updateTimer(result.session_timeout_datetime);
                }
            } catch (e) {
                console.error("Session monitor heart-beat failed", e);
            }
        };

        window.addEventListener('storage', (e) => {
            if (e.key === activityKey && e.newValue) {
                updateTimer(e.newValue);
            }
        });

        const result = await rpc('/session_timeout', {}).catch(() => ({}));
        if (result.session_timeout_datetime) {
            updateTimer(result.session_timeout_datetime);
            ['mousemove', 'keydown', 'mousedown'].forEach(type =>
                window.addEventListener(type, resetInactivityTimer, { passive: true })
            );
        }
    },
};

registry.category("services").add("sessionTimeout", sessionTimeoutService);