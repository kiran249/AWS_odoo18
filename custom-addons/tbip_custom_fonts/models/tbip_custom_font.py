# -*- coding: utf-8 -*-
import base64

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# (weight-key, CSS font-weight, CSS font-style)
_WEIGHT_MAP = [
    ('regular', 'normal', 'normal'),
    ('bold', 'bold', 'normal'),
    ('italic', 'normal', 'italic'),
    ('bold_italic', 'bold', 'italic'),
]

_FORMAT_BY_EXT = {
    'woff2': 'woff2',
    'woff': 'woff',
    'ttf': 'truetype',
    'otf': 'opentype',
}

# Recognized font-file signatures (first 4 bytes of the file).
# Anything else uploaded to a font binary field is rejected.
_FONT_MAGICS = {
    b'\x00\x01\x00\x00': 'TTF',
    b'OTTO':             'OTF',
    b'wOFF':             'WOFF',
    b'wOF2':             'WOFF2',
    b'ttcf':             'TrueType Collection',
    b'true':             'TTF (legacy Mac)',
    b'typ1':             'PostScript Type 1',
}

_FILE_FIELDS = ('regular_file', 'bold_file', 'italic_file', 'bold_italic_file')


class TbipCustomFont(models.Model):
    _name = 'tbip.custom.font'
    _description = 'Custom Font'
    _order = 'sequence, name'

    name = fields.Char(required=True)
    font_family = fields.Char(
        required=True,
        help="CSS font-family name used in the generated stylesheet, e.g. "
             "'Cabin Sketch'. Must be unique.",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    source = fields.Selection(
        [('bundled', 'Bundled with module'),
         ('system', 'System font (installed on user OS)')],
        default='bundled',
        required=True,
        help="'Bundled' - read from the module's static/src/fonts folder.\n"
    )

    unicode_range = fields.Char(
        string='Unicode Range',
        help="Optional CSS unicode-range value restricting this font to "
             "specific character codepoints. Leave empty to apply to all "
             "characters. Common ranges:\n"
             "  Latin:    U+0000-024F\n"
             "  Lao:      U+0E80-0EFF\n"
             "  Thai:     U+0E00-0E7F\n"
             "  CJK:      U+4E00-9FFF\n"
             "  Arabic:   U+0600-06FF\n"
             "  Cyrillic: U+0400-04FF",
    )

    lang_ids = fields.Many2many(
        'res.lang',
        'tbip_custom_font_lang_rel',
        'font_id', 'lang_id',
        string='Preferred for Languages',
        help="Languages this font should be prioritised for. When a user's "
             "UI language matches one of these, this font moves to the "
             "front of the CSS font-family stack for that user. Leave empty "
             "for a language-neutral font that keeps its Settings position.",
    )

    # --- Bundled font source (files placed under static/src/fonts/<folder>/) ---
    static_folder = fields.Char(
        string='Fonts Folder',
        help="Folder name under static/src/fonts/ containing this font's "
             "files (bundled fonts only).",
    )
    bundled_regular_filename = fields.Char(string='Regular filename')
    bundled_bold_filename = fields.Char(string='Bold filename')
    bundled_italic_filename = fields.Char(string='Italic filename')
    bundled_bold_italic_filename = fields.Char(string='Bold Italic filename')

    # # --- Uploaded font source (stored as binary attachments on the record) ---
    # regular_file = fields.Binary(string='Regular (.ttf/.woff/.woff2)')
    # regular_filename = fields.Char()
    # bold_file = fields.Binary(string='Bold')
    # bold_filename = fields.Char()
    # italic_file = fields.Binary(string='Italic')
    # italic_filename = fields.Char()
    # bold_italic_file = fields.Binary(string='Bold Italic')
    # bold_italic_filename = fields.Char()

    preview_text = fields.Char(
        default='The quick brown fox jumps over the lazy dog 0123456789',
    )

    _sql_constraints = [
        ('font_family_uniq', 'unique(font_family)',
         'A font with this font-family name already exists.'),
    ]

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    # @api.constrains(*_FILE_FIELDS)
    # def _check_font_file_signatures(self):
    #     """Reject anything that isn't actually a font.
    #
    #     Binary fields on Odoo return base64-encoded bytes; decode the
    #     first few bytes and compare against the known font-file magic
    #     numbers. This blocks admins from (accidentally or otherwise)
    #     uploading executables/scripts/whatever renamed to .ttf.
    #     """
    #     for record in self:
    #         for field_name in _FILE_FIELDS:
    #             data = record[field_name]
    #             if not data:
    #                 continue
    #             try:
    #                 # b64decode accepts str or bytes; decode only enough
    #                 # to inspect the magic (validate=False by default).
    #                 raw = base64.b64decode(data)
    #             except Exception:
    #                 raise ValidationError(_(
    #                     "The file uploaded for '%s' could not be decoded.",
    #                     record._fields[field_name].string,
    #                 ))
    #             if len(raw) < 4 or raw[:4] not in _FONT_MAGICS:
    #                 raise ValidationError(_(
    #                     "The file uploaded for '%(field)s' on '%(name)s' is "
    #                     "not a recognised font. Expected TTF, OTF, WOFF, or "
    #                     "WOFF2.",
    #                     field=record._fields[field_name].string,
    #                     name=record.name or _('this font'),
    #                 ))

    # ------------------------------------------------------------------
    # URL / CSS generation
    # ------------------------------------------------------------------
    def _get_weight_url(self, key):
        """Public URL for a given weight of this font, or False if the
        weight has no file configured."""
        self.ensure_one()
        if self.source == 'bundled':
            filename = self['bundled_%s_filename' % key]
            if not filename or not self.static_folder:
                return False
            return '/tbip_custom_fonts/static/src/fonts/%s/%s' % (
                self.static_folder, filename,
            )
        binary_field = '%s_file' % key
        filename_field = '%s_filename' % key
        if not self[binary_field]:
            return False
        return '/web/content/tbip.custom.font/%s/%s/%s' % (
            self.id, binary_field, self[filename_field] or 'font',
        )

    @staticmethod
    def _format_for_url(url):
        ext = url.rsplit('.', 1)[-1].lower()
        return _FORMAT_BY_EXT.get(ext, 'truetype')

    def _get_font_face_css(self):
        """Build @font-face rule(s) for this font, one per weight that
        actually has a file configured. System fonts return an empty
        string - they're used purely by their font-family name and rely
        on the user's OS having the font installed."""
        self.ensure_one()
        if self.source == 'system':
            return ''
        rules = []
        for key, weight, style in _WEIGHT_MAP:
            url = self._get_weight_url(key)
            if not url:
                continue
            ur = ''
            if self.unicode_range:
                ur = " unicode-range: %s;" % self.unicode_range
            rules.append(
                "@font-face { font-family: '%s'; font-weight: %s; "
                "font-style: %s; src: url('%s') format('%s'); "
                "font-display: swap;%s }" % (
                    self.font_family, weight, style, url,
                    self._format_for_url(url), ur,
                )
            )
        return '\n'.join(rules)
