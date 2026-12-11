/** @odoo-module */

import { registry } from "@web/core/registry";
import { reactive } from "@odoo/owl";
import { session } from "@web/session";

const MAX_LINES = 1500;
const HEARTBEAT_MS = 25000;

/** Raw JSON-RPC call (no rpc service needed) */
async function rpc(url) {
    const r = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", method: "call", id: 1, params: {} }),
    });
    return (await r.json()).result;
}

const devConsoleService = {
    dependencies: ["bus_service"],

    start(env, { bus_service }) {
        const state = reactive({
            lines: [],
            running: false,
            hasAccess: session.dev_console_access || false,
        });

        let hb = null;

        async function start() {
            if (state.running || !state.hasAccess) return;
            await rpc("/dev_console/register");
            state.running = true;

            bus_service.subscribe("dev_console/log", (payload) => {
                state.lines.push(payload);
                if (state.lines.length > MAX_LINES) {
                    state.lines.splice(0, state.lines.length - MAX_LINES);
                }
            });

            hb = setInterval(() => rpc("/dev_console/heartbeat").catch(() => {}), HEARTBEAT_MS);
        }

        async function stop() {
            if (!state.running) return;
            await rpc("/dev_console/unregister").catch(() => {});
            state.running = false;
            if (hb) { clearInterval(hb); hb = null; }
        }

        function clear() {
            state.lines.splice(0, state.lines.length);
        }

        return { state, start, stop, clear };
    },
};

registry.category("services").add("dev_console", devConsoleService);
