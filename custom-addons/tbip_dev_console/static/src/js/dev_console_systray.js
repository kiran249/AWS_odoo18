/** @odoo-module */

import { Component, useState, useRef, onMounted, onWillUnmount, useEffect } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

class DevConsoleSystray extends Component {
    static template = "tbip_dev_console.DevConsoleSystray";
    static props = {};

    setup() {
        this.devConsole = useService("dev_console");
        this.state = useState({
            showPanel: false,
            selectedLog: null,
        });
        this.logContainerRef = useRef("logContainer");
        this.autoScroll = true;

        useEffect(
            () => {
                if (this.state.showPanel && this.autoScroll) {
                    this._scrollToBottom();
                }
            },
            () => [this.devConsole.state.logCount, this.state.showPanel]
        );
    }

    get hasAccess() {
        return this.devConsole.state.hasAccess;
    }

    get isActive() {
        return this.devConsole.state.isActive;
    }

    get isPaused() {
        return this.devConsole.state.isPaused;
    }

    get unreadCount() {
        return this.devConsole.state.unreadCount;
    }

    get filteredLogs() {
        return this.devConsole.getFilteredLogs();
    }

    get currentFilter() {
        return this.devConsole.state.filter;
    }

    togglePanel() {
        this.state.showPanel = !this.state.showPanel;
        if (this.state.showPanel) {
            this.devConsole.state.unreadCount = 0;
        }
    }

    async toggleActive() {
        if (this.isActive) {
            await this.devConsole.stop();
        } else {
            await this.devConsole.start();
        }
    }

    togglePause() {
        this.devConsole.togglePause();
    }

    clearLogs() {
        this.devConsole.clearLogs();
        this.state.selectedLog = null;
    }

    exportLogs() {
        this.devConsole.exportLogs();
    }

    setFilter(filter) {
        this.devConsole.setFilter(filter);
    }

    onSearch(ev) {
        this.devConsole.setSearch(ev.target.value);
    }

    selectLog(log) {
        this.state.selectedLog =
            this.state.selectedLog === log ? null : log;
    }

    getTypeIcon(type) {
        const icons = {
            sql: "fa-database",
            rpc: "fa-exchange",
            print: "fa-terminal",
            error: "fa-exclamation-triangle",
            info: "fa-info-circle",
        };
        return icons[type] || "fa-circle";
    }

    getTypeColor(type) {
        const colors = {
            sql: "#61afef",
            rpc: "#c678dd",
            print: "#98c379",
            error: "#e06c75",
            info: "#56b6c2",
        };
        return colors[type] || "#abb2bf";
    }

    formatTime(timestamp) {
        if (!timestamp) return "";
        const d = new Date(timestamp);
        return d.toLocaleTimeString("en-US", { hour12: false }) +
            "." + String(d.getMilliseconds()).padStart(3, "0");
    }

    formatDuration(ms) {
        if (!ms || ms === 0) return "";
        if (ms < 1) return `${(ms * 1000).toFixed(0)}μs`;
        if (ms < 1000) return `${ms.toFixed(1)}ms`;
        return `${(ms / 1000).toFixed(2)}s`;
    }

    openFullPage() {
        // Open in new tab
        window.open("/dev_console/fullpage", "_blank");
    }

    _scrollToBottom() {
        const el = this.logContainerRef.el;
        if (el) {
            requestAnimationFrame(() => {
                el.scrollTop = el.scrollHeight;
            });
        }
    }

    onLogScroll(ev) {
        const el = ev.target;
        const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 50;
        this.autoScroll = atBottom;
    }
}

// Register in systray
registry.category("systray").add("tbip_dev_console.DevConsoleSystray", {
    Component: DevConsoleSystray,
}, { sequence: 1 });
