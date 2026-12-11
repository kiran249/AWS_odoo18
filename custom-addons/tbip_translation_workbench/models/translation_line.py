import re

from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError

# Matches %s, %d, %(name)s and {} / {name} style placeholders.
PLACEHOLDER_RE = re.compile(r'%(?:\([^)]*\))?[sdifgexXrouc%]|\{[^}]*\}')


class TranslationLine(models.Model):
    _name = 'translation.line'
    _description = 'Translation Workbench Line'
    _order = 'location_label, source_term'

    task_id = fields.Many2one(
        'translation.task', string='Task', required=True,
        ondelete='cascade', index=True)
    lang = fields.Char(related='task_id.lang_code', store=True)
    module_name = fields.Char(related='task_id.module_name', store=True)

    source_term = fields.Text(string='English', readonly=True)
    value = fields.Text(string='Translation')
    location_label = fields.Char(string='Where It Appears', readonly=True)

    # PO metadata, hidden from the translator (newline separated lists).
    po_key = fields.Text()
    po_reference = fields.Text()   # e.g. code:addons/x/models/y.py:0
    po_comments = fields.Text()    # e.g. odoo-python / odoo-javascript

    state = fields.Selection(
        [('todo', 'To Do'), ('done', 'Done')],
        compute='_compute_state', store=True, string='Status')

    @api.depends('value')
    def _compute_state(self):
        for line in self:
            line.state = 'done' if line.value else 'todo'

    # ------------------------------------------------------------------
    # Placeholder safety
    # ------------------------------------------------------------------
    @staticmethod
    def _placeholders(text):
        if not text:
            return []
        return sorted(PLACEHOLDER_RE.findall(text))

    @api.constrains('value')
    def _check_placeholders(self):
        for line in self:
            if not line.value:
                continue
            src = line._placeholders(line.source_term)
            tgt = line._placeholders(line.value)
            if src != tgt:
                raise ValidationError(_(
                    'The translation for "%(src)s" must keep the same '
                    'placeholders as the English text.\n\n'
                    'English: %(a)s\nTranslation: %(b)s\n\n'
                    'Copy placeholders such as %%s or %%(name)s exactly; do '
                    'not translate or reorder them.',
                    src=(line.source_term or '')[:80],
                    a=', '.join(src) or _('(none)'),
                    b=', '.join(tgt) or _('(none)'),
                ))

    # ------------------------------------------------------------------
    # Applied code translations (read by the _() hook and ir.http)
    # ------------------------------------------------------------------
    # Applied code/JS overrides live in ir.config_parameter, NOT in this
    # table — so applied rows can be deleted and the table stays small.
    # One param per (lang, kind): a JSON {module: {source: translation}}.
    _PARAM = 'translation_workbench.%s.%s'   # % (kind, lang)

    @api.model
    @tools.ormcache('lang', 'kind')
    def _get_code_overrides(self, lang, kind):
        """{module: {source: translation}} for applied python or web terms.

        Reads one JSON config param. Cached; invalidated on apply via
        registry.clear_cache(). Called from inside _() lookups, so it stays
        cheap and side-effect free.
        """
        import json
        raw = self.env['ir.config_parameter'].sudo().get_param(
            self._PARAM % (kind, lang))
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except Exception:
            return {}

    @api.model
    def _store_code_overrides(self, module, lang, code_lines):
        """Merge the given code/JS lines into the override params."""
        import json
        Param = self.env['ir.config_parameter'].sudo()
        buckets = {'python': {}, 'web': {}}
        for line in code_lines:
            if not line.value:
                continue
            kind = 'web' if 'odoo-javascript' in (line.po_comments or '') \
                else 'python'
            buckets[kind][line.source_term] = line.value
        for kind, terms in buckets.items():
            if not terms:
                continue
            key = self._PARAM % (kind, lang)
            data = {}
            raw = Param.get_param(key)
            if raw:
                try:
                    data = json.loads(raw)
                except Exception:
                    data = {}
            data.setdefault(module, {}).update(terms)
            Param.set_param(key, json.dumps(data, ensure_ascii=False))

    def action_apply_translations(self):
        """List header button: apply the task currently being edited."""
        tasks = self.mapped('task_id') or self.env['translation.task'].browse(
            self.env.context.get('default_task_id')).exists()
        if not tasks:
            raise ValidationError(_(
                'Select the rows to apply, or open a task from Translation '
                'Tasks first.'))
        action = False
        for task in tasks:
            action = task.action_apply_translations()
        return action

    # ------------------------------------------------------------------
    # PO generation — same structure as Settings > Export Translation
    # ------------------------------------------------------------------
    @api.model
    def _build_po_bytes(self, lines):
        module = lines[:1].module_name or ''
        lang = lines[:1].lang or ''

        def esc(s):
            s = (s or '').replace('\\', '\\\\').replace('"', '\\"')
            return s.replace('\n', '\\n')

        out = [
            '# Translation of Odoo Server.',
            '# This file contains the translation of the following modules:',
            '# \t* %s' % module,
            '#',
            'msgid ""',
            'msgstr ""',
            '"Project-Id-Version: Odoo Server 18.0\\n"',
            '"MIME-Version: 1.0\\n"',
            '"Content-Type: text/plain; charset=UTF-8\\n"',
            '"Content-Transfer-Encoding: \\n"',
            '"Language: %s\\n"' % lang,
            '',
        ]
        for line in lines.sorted(key=lambda l: l.source_term or ''):
            if not line.source_term:
                continue
            out.append('#. module: %s' % (line.module_name or module))
            for tag in (line.po_comments or '').splitlines():
                if tag.strip():
                    out.append('#. %s' % tag.strip())
            for ref in (line.po_reference or '').splitlines():
                if ref.strip():
                    out.append('#: %s' % ref.strip())
            out.append('msgid "%s"' % esc(line.source_term))
            out.append('msgstr "%s"' % esc(line.value or ''))
            out.append('')
        return '\n'.join(out).encode('utf-8')
