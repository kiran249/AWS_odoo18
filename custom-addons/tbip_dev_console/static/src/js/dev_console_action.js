/** @odoo-module */

import { Component, useState, useRef, onMounted, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

const POLL_MS = 3000;   // 3 seconds — plenty for a monitoring view
const MAX_LINES = 2000;

class TerminalAction extends Component {
    static template = "tbip_dev_console.TerminalAction";
    static props = ["*"];

    setup() {
        this.state = useState({ lines: [], running: false });
        this.termRef = useRef("terminal");
        this._autoScroll = true;
        this._pollTimer = null;
        this._alive = true;

        onMounted(async () => {
            if (!session.dev_console_access) return;
            await this._register();
            this._startPoll();
        });

        onWillUnmount(() => {
            this._alive = false;
            this._stopPoll();
            this._unregister();
        });
    }

    async _register() {
        try {
            await this._rpc("/dev_console/register");
            this.state.running = true;
        } catch (e) {
            console.error("DevConsole register failed:", e);
        }
    }

    async _unregister() {
        try { await this._rpc("/dev_console/unregister"); } catch (_) {}
        this.state.running = false;
    }

    _startPoll() {
        this._pollTimer = setInterval(() => this._poll(), POLL_MS);
    }

    _stopPoll() {
        if (this._pollTimer) {
            clearInterval(this._pollTimer);
            this._pollTimer = null;
        }
    }

    async _poll() {
        if (!this._alive) return;
        try {
            const resp = await fetch("/dev_console/poll");
            if (!resp.ok) return;
            const logs = await resp.json();
            if (logs && logs.length) {
                for (const l of logs) this.state.lines.push(l);
                if (this.state.lines.length > MAX_LINES) {
                    this.state.lines.splice(0, this.state.lines.length - MAX_LINES);
                }
                if (this._autoScroll) this._scroll();
            }
        } catch (_) {}
    }

    async _rpc(url) {
        const r = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ jsonrpc: "2.0", method: "call", id: 1, params: {} }),
        });
        return (await r.json()).result;
    }

    _scroll() {
        const el = this.termRef.el;
        if (el) requestAnimationFrame(() => { el.scrollTop = el.scrollHeight; });
    }

    get lines() { return this.state.lines; }
    get running() { return this.state.running; }

    typeColor(t) {
        return {
            sql: '#61afef', rpc: '#c678dd', print: '#98c379',
            error: '#e06c75', info: '#56b6c2', warning: '#d29922',
            debug: '#636d83',
        }[t] || '#8b949e';
    }

    typeLabel(t) {
        return (t || 'log').toUpperCase().padEnd(7);
    }

    fmtDur(ms) {
        if (!ms) return '';
        return ms < 1000 ? `${ms.toFixed(1)}ms` : `${(ms / 1000).toFixed(2)}s`;
    }

    onScroll(ev) {
        const el = ev.target;
        this._autoScroll = (el.scrollHeight - el.scrollTop - el.clientHeight) < 40;
    }

    clear() { this.state.lines.splice(0, this.state.lines.length); }
}

registry.category("actions").add("tbip_dev_console.TerminalAction", TerminalAction);
