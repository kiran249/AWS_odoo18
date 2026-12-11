/** @odoo-module **/
 
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { rpc } from "@web/core/network/rpc";
import { session } from "@web/session";                      // 1. import session
const { Component, useRef, onMounted } = owl;                // 2. import onMounted
 
class LanguageSystray extends Component {
 
    setup() {                                                 // 3. remove async
        this.action = useService("action");
        this.LanguageSelector = useRef("language_selector");
 
        onMounted(async () => {                               // 4. wrap in onMounted
            const result = await rpc("/language_selector/options");
            const lang_data = Array.isArray(result) ? result : result.languages;
            const current_lang = Array.isArray(result) ? session.lang : result.current_lang;
            this.renderLanguage(lang_data, current_lang);
        });
    }
 
    renderLanguage(data, current_lang) {
        const select = this.LanguageSelector.el;
        data.forEach((ev) => {
            const option = document.createElement("option");
            option.value = ev.code;
            option.text = ev.name;
            option.className = "language_options";
            if (current_lang && ev.code === current_lang) {
                option.selected = true;
            }
            select.append(option);
        });
        if (current_lang && select.value !== "0") {
            const placeholder = select.querySelector('option[value="0"]');
            if (placeholder) placeholder.remove();
        }
    }
 
    async onChangeLang() {
        const lang_code = this.LanguageSelector.el.value;
        if (!lang_code || lang_code === "0") return;
        await rpc("/language_selector/change", { code: lang_code });
        await this.action.doAction("reload_context");
    }
}
 
LanguageSystray.template = "LanguageSystray";
registry.category("systray").add("LanguageSystray", { Component: LanguageSystray });
 