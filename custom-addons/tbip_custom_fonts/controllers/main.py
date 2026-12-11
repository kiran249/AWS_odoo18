# -*- coding: utf-8 -*-
import hashlib

from odoo import http
from odoo.http import request

_BACKEND_SELECTOR = 'body, body *'

# After the universal font rule, two categories of elements need their
# original font-family restored, or they render as broken glyphs / lose
# their pixel-precise character alignment:
#
#   1. Icons - render by codepoint lookup in a dedicated icon font
#      (FontAwesome, Odoo UI icons). Without the icon font they show as
#      squares or wrong glyphs.
#
#   2. Code editors and code display - Ace (the XML view architecture
#      editor, Studio, dev tools), CodeMirror, plus <code>/<pre>/<kbd>
#      elements. These need monospace metrics so characters like <, >,
#      quotes and whitespace line up predictably. Overriding this with
#      a proportional font (especially a script-specific one like
#      Phetsarath OT whose Latin glyphs are variable-width) breaks the
#      layout and can make individual characters visually vanish under
#      the cursor caret.
_ICON_RESTORE_CSS = """
.fa, .fas, .far, .fab, .fal, .fa-solid, .fa-regular, .fa-brands,
[class^="fa-"], [class*=" fa-"],
.oi, [class^="oi-"], [class*=" oi-"],
i, .o_icon, [class*="_icon"], [class*="icon-"] {
    font-family: "FontAwesome", "odoo_ui_icons" !important;
}
.ace_editor, .ace_editor *,
.CodeMirror, .CodeMirror *,
.o_ace_view_editor, .o_ace_view_editor *,
code, pre, kbd, samp, tt, var {
    font-family: Menlo, Consolas, "DejaVu Sans Mono", "Courier New", monospace !important;
}
"""


class TbipCustomFontController(http.Controller):

    @http.route(
        '/tbip_custom_fonts/font/backend.css',
        type='http', auth='public', methods=['GET'], csrf=False,
    )
    def backend_css(self, **kwargs):
        icp = request.env['ir.config_parameter'].sudo()
        primary_id = icp.get_param('tbip_custom_fonts.backend_font_id')
        fallback_raw = icp.get_param(
            'tbip_custom_fonts.backend_fallback_font_ids', '')
        fallback_ids = [
            int(i) for i in fallback_raw.split(',') if i.strip().isdigit()
        ]

        Font = request.env['tbip.custom.font'].sudo()
        primary = Font
        if primary_id:
            primary = Font.browse(int(primary_id)).exists()
        fallbacks = Font.browse(fallback_ids).exists()
        # Base stack: primary first, then fallbacks (deduped)
        all_fonts = primary + (fallbacks - primary)

        # Reorder by user language: any font whose lang_ids contains the
        # current user's language moves to the front of the stack (kept in
        # its original relative order). Fonts with no lang_ids at all are
        # language-neutral and stay in their Settings position. This lets a
        # single Settings config serve every user's language: e.g. with
        # Primary=Times New Roman and Fallback=Phetsarath OT (lang=Lao),
        # English users get 'TNR, PO, sans-serif' while Lao users get
        # 'PO, TNR, sans-serif' - so their preferred script leads for them
        # but the other font still handles cross-script content.
        user_lang_code = request.env.user.lang or 'en_US'
        user_lang = request.env['res.lang'].sudo().with_context(
            active_test=False,
        ).search([('code', '=', user_lang_code)], limit=1)
        if user_lang:
            lang_match = all_fonts.filtered(lambda f: user_lang in f.lang_ids)
            others = all_fonts - lang_match
            all_fonts = lang_match + others

        # Build ETag from user lang + id/write_date of every font in the
        # stack. Any change (selection, edit, addition of a fallback, user
        # switching language) invalidates the cache; unchanged requests
        # get a cheap 304.
        etag_parts = [user_lang_code] + [
            '%s-%s' % (f.id, f.write_date or '') for f in all_fonts
        ]
        etag_source = '|'.join(etag_parts) or 'none'
        etag = '"%s"' % hashlib.md5(etag_source.encode('utf-8')).hexdigest()

        if request.httprequest.headers.get('If-None-Match') == etag:
            return request.make_response('', status=304, headers=[
                ('ETag', etag),
                ('Cache-Control', 'private, must-revalidate, max-age=3600'),
            ])

        if all_fonts:
            face_rules = [f._get_font_face_css() for f in all_fonts]
            face_rules = [r for r in face_rules if r]  # drop empties (system)
            family_stack = ["'%s'" % f.font_family for f in all_fonts]
            family_stack.append('sans-serif')
            css = "%s\n%s { font-family: %s !important; }\n%s" % (
                '\n'.join(face_rules),
                _BACKEND_SELECTOR,
                ', '.join(family_stack),
                _ICON_RESTORE_CSS,
            )
        else:
            css = '/* tbip_custom_fonts: no backend font configured */'

        return request.make_response(css, headers=[
            ('Content-Type', 'text/css; charset=utf-8'),
            ('ETag', etag),
            ('Cache-Control', 'private, must-revalidate, max-age=3600'),
        ])
