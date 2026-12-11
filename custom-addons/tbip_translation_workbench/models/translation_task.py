import base64
import io
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools.translate import TranslationModuleReader, TranslationImporter

_logger = logging.getLogger(__name__)

# Friendly "Where It Appears" labels for model references (by field name).
MODEL_REF_LABELS = {
    'ir.model.fields,field_description': 'Field label',
    'ir.model.fields,help': 'Help / tooltip',
    'ir.model.fields.selection,name': 'Status / selection option',
    'ir.model,name': 'Model name',
    'ir.ui.menu,name': 'Menu',
    'ir.actions.act_window,name': 'Window / action title',
    'ir.actions.act_window,help': 'Empty-screen help',
    'ir.model.constraint,message': 'Validation message',
    'ir.ui.view,arch_db': 'Screen text (view)',
}


class TranslationTask(models.Model):
    _name = 'translation.task'
    _description = 'Translation Workbench Task'
    _order = 'create_date desc'

    name = fields.Char(compute='_compute_name', store=True)
    module_id = fields.Many2one(
        'ir.module.module', string='Module', required=True,
        domain="[('state', '=', 'installed')]", ondelete='cascade')
    module_name = fields.Char(related='module_id.name', store=True)
    lang_id = fields.Many2one(
        'res.lang', string='Language', required=True,
        domain="[('active', '=', True)]", ondelete='cascade')
    lang_code = fields.Char(related='lang_id.code', store=True)
    line_ids = fields.One2many(
        'translation.line', 'task_id', string='Translations')
    total_count = fields.Integer(
        string='Total Strings', readonly=True,
        help='Total translatable strings in the module (set at load).')
    pending_count = fields.Integer(compute='_compute_progress', store=True)
    done_count = fields.Integer(compute='_compute_progress', store=True)
    progress = fields.Float(
        compute='_compute_progress', store=True, string='Progress %')
    state = fields.Selection(
        [('draft', 'Not Loaded'),
         ('in_progress', 'In Progress'),
         ('completed', 'Completed')],
        default='draft', string='Status')

    _sql_constraints = [
        ('module_lang_uniq', 'unique(module_id, lang_id)',
         'A task already exists for this module and language.'),
    ]

    @api.depends('module_id', 'lang_id')
    def _compute_name(self):
        for task in self:
            if task.module_id and task.lang_id:
                task.name = '%s - %s' % (
                    task.module_id.shortdesc or task.module_id.name,
                    task.lang_id.name)
            else:
                task.name = _('New Translation Task')

    @api.depends('line_ids', 'total_count')
    def _compute_progress(self):
        """Only untranslated rows are stored, so pending = len(line_ids).
        done = total - pending; total is fixed at load time.
        """
        for task in self:
            total = task.total_count or 0
            # pending = len(task.line_ids)
            pending = len(task.line_ids.filtered(lambda l: not l.value))
            done = max(total - pending, 0)
            task.pending_count = pending
            task.done_count = done
            task.progress = (done / total * 100.0) if total else 0.0
            if total and pending == 0:
                task.state = 'completed'
            elif total:
                task.state = 'in_progress'

    # ------------------------------------------------------------------
    # Load strings (manager)
    # ------------------------------------------------------------------
    def action_load_strings(self):
        """Load ONLY the still-untranslated terms into translation.line.

        Terms Odoo already has a translation for are counted but not stored,
        so the table stays small (just the to-do work). total_count keeps the
        full term count for progress; done = total - pending.
        """
        self.ensure_one()
        self._check_manager()
        existing = {l.source_term: l for l in self.line_ids}
        terms = self._collect_terms()
        create_vals = []
        pending_sources = set()

        # for source, term in terms.items():
        #     if term['value']:
        #         # Already translated in Odoo -> don't store, just count it.
        #         continue
        #     pending_sources.add(source)
        #     vals = {
        #         'po_key': source,
        #         'po_reference': '\n'.join(term['refs']),
        #         'po_comments': '\n'.join(term['tags']),
        #         'location_label': term['label'],
        #     }
        #     line = existing.get(source)
        #     if line:
        #         line.write(vals)
        #     else:
        #         vals.update({'task_id': self.id, 'source_term': source})
        #         create_vals.append(vals)
        for source, term in terms.items():
            pending_sources.add(source)
            vals = {
                'po_key': source,
                'po_reference': '\n'.join(term['refs']),
                'po_comments': '\n'.join(term['tags']),
                'location_label': term['label'],
            }
            line = existing.get(source)
            if line:
                line.write(vals)
            else:
                vals.update({
                    'task_id': self.id,
                    'source_term': source,
                    'value': term['value'] or False,
                })
                create_vals.append(vals)

        if create_vals:
            self.env['translation.line'].create(create_vals)
        # Drop lines no longer pending (translated elsewhere, or term gone).
        self.line_ids.filtered(
            lambda l: l.source_term not in pending_sources).unlink()
        self.total_count = len(terms)
        self._compute_progress()
        return self._open_lines_action()

    def _collect_terms(self):
        """Group the module's terms by English source, like a PO export.

        TranslationModuleReader yields tuples:
        (module, type, name, res_id, source, value, comments)
        """
        self.ensure_one()
        reader = TranslationModuleReader(
            self.env.cr, modules=[self.module_name], lang=self.lang_code)
        terms = {}
        for module, ttype, name, res_id, source, value, comments in reader:
            # Only load code strings — python _(), JS _t(), Owl XML templates.
            # model / model_terms translations live in per-record JSONB and are
            # handled by the standard Settings → Translations export/import.
            if ttype != 'code':
                continue
            if module != self.module_name or not source or not source.strip():
                continue
            term = terms.setdefault(source, {
                'refs': [], 'tags': [], 'value': False, 'labels': []})
            ref = '%s:%s:%s' % (ttype, name, res_id)
            if ref not in term['refs']:
                term['refs'].append(ref)
            for tag in (comments or []):
                if tag and tag not in term['tags']:
                    term['tags'].append(tag)
            if value and not term['value']:
                term['value'] = value
            label = self._label_for(ttype, name, comments)
            if label not in term['labels']:
                term['labels'].append(label)
        for term in terms.values():
            term['label'] = ', '.join(term.pop('labels'))
        return terms

    @staticmethod
    def _label_for(ttype, name, comments):
        comments = comments or []
        if ttype == 'code':
            if 'odoo-javascript' in comments:
                return 'Screen text (JavaScript)'
            return 'Validation / code message'
        return MODEL_REF_LABELS.get(name, 'Field label / data')

    def _open_lines_action(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'translation.line',
            'view_mode': 'list,form',
            'domain': [('task_id', '=', self.id)],
            'context': {
                'default_task_id': self.id,
                'search_default_untranslated': 1,
            },
            'target': 'current',
        }

    # ------------------------------------------------------------------
    # Apply (translator) — no files, no module upgrade
    # ------------------------------------------------------------------
    def action_apply_translations(self):
        """Make the current translations live.

        1. Field labels, selections, menus, view text: loaded with the
           native importer (same as Settings > Import Translation) -> JSONB.
        2. Python _() and JS/OWL strings: stored in override config params
           and served by the hooks in code_translation_patch.py / ir_http.py.
           Applied rows are then deleted so the to-do table stays small.
        """
        self.ensure_one()
        if not self.env.user.has_group(
                'tbip_translation_workbench.group_translator'):
            raise UserError(_('Only translators can apply translations.'))
        task = self.sudo()
        Line = self.env['translation.line'].sudo()
        filled = task.line_ids.filtered('value')
        if not filled:
            return self._notify_applied()

        # 1. All types -> native importer (JSONB for model terms; code rows
        #    are ignored by the importer but harmless to include).
        buf = io.BytesIO(Line._build_po_bytes(filled))
        buf.name = '%s.po' % task.lang_code
        importer = TranslationImporter(self.env.cr)
        importer.load(buf, 'po', task.lang_code)
        importer.save(overwrite=True)

        # 2. Code / JS terms -> persist into the per-(module,lang) override
        #    store read by the runtime hooks.
        code_lines = filled.filtered(
            lambda l: 'odoo-python' in (l.po_comments or '')
            or 'odoo-javascript' in (l.po_comments or ''))
        Line._store_code_overrides(
            task.module_name, task.lang_code, code_lines)

        self._compute_progress()

        # Invalidate caches (override cache + webclient translations hash),
        # signalled to all workers.
        self.env.registry.clear_cache()
        return self._notify_applied()

    def _notify_applied(self):

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Translations applied'),
                'message': _(
                    'Messages and field labels are live now. Reload the page '
                    '(F5) to see translated screen buttons and text.'),
                'type': 'success',
                'sticky': False,
            },
        }

    # ------------------------------------------------------------------
    # Download PO (manager) — to commit into the module's i18n/ in git
    # ------------------------------------------------------------------
    def action_download_po(self):
        self.ensure_one()
        self._check_manager()
        po_bytes = self.env['translation.line']._build_po_bytes(self.line_ids)
        attachment = self.env['ir.attachment'].create({
            'name': '%s.po' % self.lang_code,
            'type': 'binary',
            'datas': base64.b64encode(po_bytes),
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'text/x-gettext-translation',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }

    def _check_manager(self):
        if not self.env.user.has_group(
                'tbip_translation_workbench.group_translation_manager'):
            raise UserError(_('Only a Translation Manager can do this.'))
