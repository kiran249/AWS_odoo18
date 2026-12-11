/** @odoo-module */
// Applies the enhanced-table features to every x2many widget in the fields
// registry -- core and custom ones alike, including those registered by
// modules loaded after this file. Each widget keeps its own class, template
// and renderer: the features are layered on top as a subclass.
import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";
import { enhanceX2ManyField } from "@tbip_web_o2m_enhanced/o2m_enhanced_field";

const fieldRegistry = registry.category("fields");

function isX2ManyComponent(Component) {
    return (
        typeof Component === "function" &&
        (Component === X2ManyField || Component.prototype instanceof X2ManyField)
    );
}

function enhanceEntry(key, entry) {
    if (!entry || !isX2ManyComponent(entry.component) || entry.component.o2mEnhanced) {
        return;
    }
    fieldRegistry.add(
        key,
        { ...entry, component: enhanceX2ManyField(entry.component) },
        { force: true }
    );
}

// Only for users in the "Enhanced Tables / User" group (see ir_http.py):
// other users keep Odoo's widgets untouched.
if (session.o2m_enhanced_allowed) {
    for (const [key, entry] of fieldRegistry.getEntries()) {
        enhanceEntry(key, entry);
    }
    fieldRegistry.addEventListener("UPDATE", (ev) => {
        const { operation, key, value } = ev.detail;
        if (operation === "add") {
            enhanceEntry(key, value);
        }
    });
}