from odoo import api, models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @api.model
    def get_translations_for_webclient(self, modules, lang):
        """Merge workbench-applied JS/OWL translations into the webclient
        translations. get_web_translations_hash() is computed from this, so
        the hash changes after Apply and a normal page reload fetches them.
        """
        result = super().get_translations_for_webclient(modules, lang)
        if not (isinstance(result, tuple) and len(result) == 2):
            return result
        translations, lang_params = result
        lang = lang or self.env.context.get('lang')
        if not lang or 'translation.line' not in self.env.registry:
            return result
        overrides = self.env['translation.line'].sudo()._get_code_overrides(
            lang, 'web')
        if not overrides:
            return result

        merged = dict(translations)
        for module, terms in overrides.items():
            if module not in merged:
                continue
            current = merged[module] or {}
            messages = {m['id']: m['string']
                        for m in (current.get('messages') or ())}
            messages.update(terms)
            merged[module] = dict(current, messages=tuple(
                {'id': src, 'string': val} for src, val in messages.items()))
        return merged, lang_params
