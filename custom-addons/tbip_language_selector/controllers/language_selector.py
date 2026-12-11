# -*- coding: utf-8 -*-

from odoo import http
from odoo.http import request


class LanguageSelector(http.Controller):

    @http.route('/language_selector/options', auth='public', type='json')
    def get_activated_languages(self):
        languages = [{'name': res_lang_id.name,
                      'code': res_lang_id.code}
                     for res_lang_id in request.env['res.lang'].sudo().search([])]

        # Also return the current user's active language so JS can pre-select it
        current_lang = request.env.user.sudo().lang or request.env.context.get('lang', 'en_US')

        return {
            'languages': languages,
            'current_lang': current_lang,
        }

    @http.route('/language_selector/change', auth='public', type='json')
    def change_active_languages(self, **kw):
        """
        Summary:
            getting value of the selected language and change the language in
            the backend.
        Args:
            kw(dict):it consists of the code of the selected language.
        """
        request.env.user.sudo().update({
            'lang': kw['code']
        })
        return True