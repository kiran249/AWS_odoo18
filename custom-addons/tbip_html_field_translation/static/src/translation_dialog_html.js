/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { TranslationDialog } from "@web/views/fields/translation_dialog";
import { Wysiwyg } from "@html_editor/wysiwyg";
import { MAIN_PLUGINS } from "@html_editor/plugin_sets";

export class HtmlTranslationWysiwyg extends Component {
    static template = "tbip_html_field_translation.HtmlTranslationWysiwyg";
    static components = { Wysiwyg };
    static props = {
        termId: { type: [Number, String, Boolean] },
        content: { type: String, optional: true },
        onEditorLoad: Function,
    };

    getConfig() {
        return {
            content: this.props.content || "<p><br></p>",
            Plugins: MAIN_PLUGINS,
        };
    }

    onLoad(editor) {
        this.props.onEditorLoad(editor);
    }
}

TranslationDialog.components = {
    ...TranslationDialog.components,
    HtmlTranslationWysiwyg,
};

patch(TranslationDialog.prototype, {
    setup() {
        super.setup();
        this.htmlState = useState({ isHtml: false });
        this.editorMap = {};
        this.htmlEditorByLang = {};
        // We snapshot props.content as the initial value (what the editor
        // was told to render), NOT editor.getContent() — which fails early.
        this.initialContentByLang = {};
    },

    async loadTranslations(languages) {
        const result = await super.loadTranslations(languages);

        const translations = Array.isArray(result[0]) ? result[0] : [];
        const context = result[1] && typeof result[1] === "object" ? result[1] : {};

        if (context.translation_type === "html") {
            this.htmlState.isHtml = true;
            this._htmlTranslations = translations;
            // Snapshot initial values right from translations data, not
            // from the editors (whose DOM isn't ready yet).
            for (const t of translations) {
                if (t.lang) {
                    this.initialContentByLang[t.lang] = t.value || t.source || "";
                }
            }
            return result;
        }

        const htmlTagRegex =
            /<(?:p|div|span|br|strong|em|b|i|u|ul|ol|li|h[1-6]|table|a|img|font|blockquote)\b/i;
        const hasHtml = translations.some(
            (t) =>
                htmlTagRegex.test(t.value || "") ||
                htmlTagRegex.test(t.source || "")
        );
        if (hasHtml) {
            this.htmlState.isHtml = true;
            this._htmlTranslations = translations;
            for (const t of translations) {
                if (t.lang) {
                    this.initialContentByLang[t.lang] = t.value || t.source || "";
                }
            }
        }

        return result;
    },

    onEditorLoad(termId, editor) {
        this.editorMap[termId] = editor;
        if (this._htmlTranslations) {
            const term = this._htmlTranslations.find(
                (t, i) => (t.id || i) === termId
            );
            if (term?.lang) {
                this.htmlEditorByLang[term.lang] = editor;
            }
        }
    },

    async onSave() {
        if (this.htmlState.isHtml && Object.keys(this.htmlEditorByLang).length) {
            const { resModel, resId, fieldName } = this.props;

            const translationMap = {};
            for (const [lang, editor] of Object.entries(this.htmlEditorByLang)) {
                if (!editor.isDestroyed) {
                    try {
                        translationMap[lang] = editor.getContent();
                    } catch (err) {
                        console.warn(
                            "[tbip_html_translation] editor.getContent failed for",
                            lang, err
                        );
                    }
                }
            }

            try {
                const result = await this.env.services.orm.call(
                    resModel,
                    "tbip_save_html_translations",
                    [[resId], fieldName, translationMap, this.initialContentByLang],
                    {}
                );
                console.log("[tbip_html_translation] save result:", result);
                this.props.close();
            } catch (e) {
                console.error("[tbip_html_translation] save error:", e);
                this.env.services.notification.add(
                    "Failed to save translations: " + (e.data?.message || e.message),
                    { type: "danger" }
                );
            }
            return;
        }
        return super.onSave();
    },
});
