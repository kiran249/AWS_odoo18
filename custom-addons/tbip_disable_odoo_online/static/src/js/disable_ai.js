/** @odoo-module **/

import { ChatGPTPlugin } from "@html_editor/main/chatgpt/chatgpt_plugin";
import { patch } from "@web/core/utils/patch";

/**
 * Patch ChatGPTPlugin to:
 * - Remove the AI Copywriter toolbar button (name='chatgpt')
 * - Remove the /ChatGPT powerbox command
 * - Keep the Translate button (name='translate') intact
 */
patch(ChatGPTPlugin.prototype, {

    getToolbarItems() {
        const items = super.getToolbarItems(...arguments);
        // Filter out only the chatgpt button, keep translate
        return items.filter((item) => item.id !== "chatgpt");
    },

    getPowerboxItems() {
        // Remove /ChatGPT command from powerbox
        return [];
    },

});