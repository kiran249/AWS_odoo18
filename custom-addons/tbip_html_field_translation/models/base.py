import logging
import re
import json
from odoo import models

_logger = logging.getLogger(__name__)


def _normalize_html(html):
    if not html:
        return ''
    s = re.sub(r'\s+', ' ', html)
    s = re.sub(r'>\s+<', '><', s)
    return s.strip()


class BaseModel(models.AbstractModel):
    _inherit = 'base'

    def get_field_translations(self, field_name, langs=None):
        translations, context = super().get_field_translations(
            field_name, langs=langs,
        )
        field = self._fields.get(field_name)
        if not field or field.type != 'html':
            return translations, context

        context['translation_type'] = 'html'
        context['translation_show_source'] = False

        installed_langs = langs or [
            code for code, _ in self.env['res.lang'].get_installed()
        ]
        result_translations = []
        for lang in installed_langs:
            value = self.with_context(lang=lang)[field_name] or ''
            result_translations.append({
                'lang': lang,
                'source': value,
                'value': value,
            })
        return result_translations, context

    def tbip_save_html_translations(self, field_name, translations, original_values=None):
        self.ensure_one()
        field = self._fields.get(field_name)
        if not field or field.type != 'html':
            return False

        original_values = original_values or {}
        written_langs = []
        skipped_langs = []

        new_translations_to_write = {}
        for lang, new_value in translations.items():
            new_norm = _normalize_html(new_value)
            orig_norm = _normalize_html(original_values.get(lang, ''))
            db_value = self.with_context(lang=lang)[field_name] or ''
            db_norm = _normalize_html(db_value)
            if new_norm == orig_norm or new_norm == db_norm:
                skipped_langs.append(lang)
                continue
            new_translations_to_write[lang] = new_value
            written_langs.append(lang)

        if not new_translations_to_write:
            return {'written': [], 'skipped': skipped_langs}

        table = self._table
        column = field_name

        # ─── DEBUG: log current jsonb state BEFORE update ───
        self.env.cr.execute(
            f'SELECT "{column}"::text FROM "{table}" WHERE id = %s',
            (self.id,)
        )
        before_raw = self.env.cr.fetchone()
        _logger.warning(
            "TBIP DEBUG BEFORE — %s(%s).%s raw column = %s",
            self._name, self.id, field_name,
            (before_raw[0][:500] + '...') if before_raw and before_raw[0] and len(before_raw[0]) > 500 else (before_raw[0] if before_raw else None),
        )

        # Read current jsonb properly
        self.env.cr.execute(
            f'SELECT "{column}" FROM "{table}" WHERE id = %s',
            (self.id,)
        )
        row = self.env.cr.fetchone()
        current_jsonb = row[0] if row and row[0] else {}
        if isinstance(current_jsonb, str):
            try:
                current_jsonb = json.loads(current_jsonb)
            except (ValueError, TypeError):
                current_jsonb = {}
        if not isinstance(current_jsonb, dict):
            current_jsonb = {}

        _logger.warning(
            "TBIP DEBUG current_jsonb keys = %s",
            list(current_jsonb.keys()) if isinstance(current_jsonb, dict) else type(current_jsonb).__name__,
        )

        # Merge
        for lang, value in new_translations_to_write.items():
            current_jsonb[lang] = value
            _logger.warning(
                "TBIP DEBUG writing lang=%s value_len=%d (first 100 chars: %s)",
                lang, len(value), value[:100],
            )

        _logger.warning(
            "TBIP DEBUG final jsonb keys = %s",
            list(current_jsonb.keys()),
        )

        # Write back
        self.env.cr.execute(
            f'UPDATE "{table}" SET "{column}" = %s WHERE id = %s',
            (json.dumps(current_jsonb), self.id)
        )

        # ─── DEBUG: log AFTER update ───
        self.env.cr.execute(
            f'SELECT "{column}"::text FROM "{table}" WHERE id = %s',
            (self.id,)
        )
        after_raw = self.env.cr.fetchone()
        _logger.warning(
            "TBIP DEBUG AFTER — %s(%s).%s raw column = %s",
            self._name, self.id, field_name,
            (after_raw[0][:500] + '...') if after_raw and after_raw[0] and len(after_raw[0]) > 500 else (after_raw[0] if after_raw else None),
        )

        self.invalidate_recordset([field_name])

        # ─── DEBUG: read back via ORM in each language ───
        en_value = self.with_context(lang='en_US')[field_name] or ''
        lo_value = self.with_context(lang='lo_LA')[field_name] or ''
        _logger.warning(
            "TBIP DEBUG read-back en_US len=%d (first 80: %s)",
            len(en_value), en_value[:80],
        )
        _logger.warning(
            "TBIP DEBUG read-back lo_LA len=%d (first 80: %s)",
            len(lo_value), lo_value[:80],
        )

        return {'written': written_langs, 'skipped': skipped_langs}
