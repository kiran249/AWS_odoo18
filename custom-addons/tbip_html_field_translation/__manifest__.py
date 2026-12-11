{
    'name': 'ImpactPRO HTML Field Translation',
    "version": "18.0.0.4",
    "summary": (
        'Advanced HTML Field Translation for Odoo with a full WYSIWYG editor that '
        'replaces the default plain-text translation dialog. Works for ALL Html fields.'
    ),
    "description": """
        Replaces the plain-text tag-by-tag translation dialog for HTML fields
        with a rich WYSIWYG editor so translators see formatted content, not raw tags.

        v0.8 — Hide source column:
        ──────────────────────────
        Set translation_show_source=False so the raw HTML source column is hidden.
        The WYSIWYG editor pre-fills with source content when no translation exists,
        making the source column redundant. Dialog now matches email template behaviour.

        v0.7 — Content fix:
        ───────────────────
        Use term.value || term.source as WYSIWYG initial content so untranslated
        rows show the source content instead of a blank editor.

        v0.6 — JS fix:
        ──────────────
        Correctly destructure result[0]/result[1] from loadTranslations return value.

        v0.5 — base.py root cause fix:
        ───────────────────────────────
        translation_type='html' now always set for all html fields regardless of
        whether translation records already exist.

        v0.4 — XML fix:
        ───────────────
        Removed bogus xpath targeting non-existent '//t[@t-if=\"!props.isText\"]'.
    """,
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    'depends': ['web', 'html_editor'],
    'data': [],
    'assets': {
        'web.assets_backend': [
            'tbip_html_field_translation/static/src/translation_dialog_html.js',
            'tbip_html_field_translation/static/src/translation_dialog_html.xml',
            'tbip_html_field_translation/static/src/translation_dialog_html.scss',
        ],
    },
    'images': ['static/description/icon.png'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
