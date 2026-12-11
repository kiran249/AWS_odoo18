"""Merge workbench-applied translations into Python _() lookups.

Odoo 18 resolves _() through CodeTranslations.get_python_translations(),
which only reads i18n/*.po files from disk and is shared by every database
in the process. This wrapper adds the translations applied from the
workbench, read per database through the current HTTP request, so validation
messages translate without writing files or upgrading the target module.
Outside an HTTP request (cron, shell) the original PO translations are used.
"""
import logging

from odoo.tools.translate import CodeTranslations

_logger = logging.getLogger(__name__)

_merged_cache = {}


def _request_env():
    try:
        from odoo.http import request
        if not request:
            return None
        return getattr(request, 'env', None)
    except Exception:
        return None


def _patch():
    if getattr(CodeTranslations, '_workbench_patched', False):
        return
    original = CodeTranslations.get_python_translations

    def get_python_translations(self, module_name, lang):
        base = original(self, module_name, lang)
        try:
            env = _request_env()
            if env is None or not env.registry.ready \
                    or 'translation.line' not in env.registry:
                return base
            overrides = env['translation.line'].sudo()._get_code_overrides(
                lang, 'python').get(module_name)
            dbname = env.cr.dbname
        except Exception:
            # e.g. transaction already aborted: fall back to PO translations
            return base
        if not overrides:
            return base
        key = (dbname, module_name, lang)
        cached = _merged_cache.get(key)
        if cached and cached[0] is base and cached[1] is overrides:
            return cached[2]
        merged = dict(base)
        merged.update(overrides)
        _merged_cache[key] = (base, overrides, merged)
        return merged

    CodeTranslations.get_python_translations = get_python_translations
    CodeTranslations._workbench_patched = True
    _logger.info('Translation Workbench: python code translation hook installed')


_patch()
