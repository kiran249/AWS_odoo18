import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import cloc
from odoo.modules.module import get_module_path

_logger = logging.getLogger(__name__)


class ModuleClocReport(models.TransientModel):
    _name = 'tbip.module.cloc.report'
    _description = 'Module CLOC Report'

    module_id = fields.Many2one(
        'ir.module.module', string='Module', required=True, ondelete='cascade',
    )
    module_display_name = fields.Char(related='module_id.shortdesc', readonly=True)
    module_technical_name = fields.Char(related='module_id.name', readonly=True)
    module_path = fields.Char(string='Module Path', readonly=True)

    total_code_lines = fields.Integer(string='Code Lines', readonly=True)
    total_line_count = fields.Integer(string='Total Lines (incl. blanks/comments)', readonly=True)
    total_files = fields.Integer(string='Files Counted', readonly=True)
    total_errors = fields.Integer(string='Files with Errors', readonly=True)

    line_ids = fields.One2many(
        'tbip.module.cloc.report.line', 'report_id', string='Files',
    )

    @staticmethod
    def _split_counts(value):
        """Normalise a cloc file entry to (code_lines, total_lines).

        Odoo 18's `cloc.Cloc.modules[module][file]` stores a
        `(code_lines, total_lines)` tuple. Older/alternate variants may store
        a bare int. Handle both defensively.
        """
        if isinstance(value, tuple):
            code = int(value[0] or 0) if len(value) > 0 else 0
            total = int(value[1] or 0) if len(value) > 1 else code
            return code, total
        try:
            code = int(value or 0)
        except (TypeError, ValueError):
            code = 0
        return code, code

    def action_compute(self):
        self.ensure_one()
        module = self.module_id
        module_path = get_module_path(
            module.name, downloaded=False, display_warning=False,
        )
        if not module_path:
            raise UserError(_(
                "Cannot locate the on-disk path for module '%s'. "
                "Ensure it exists in one of the configured addons paths.",
                module.name,
            ))

        counter = cloc.Cloc()
        counter.count_path(module_path)

        key = module.name
        # cloc.Cloc groups results by the folder basename, which is the tech name.
        files = counter.modules.get(key, {}) or {}
        errors = counter.errors.get(key, {}) or {}

        # Prefer the aggregated totals kept by cloc.Cloc itself.
        code_total = 0
        line_total = 0
        if hasattr(counter, 'code'):
            try:
                code_total = int(counter.code.get(key, 0) or 0)
            except (TypeError, ValueError):
                code_total = 0
        if hasattr(counter, 'total'):
            try:
                line_total = int(counter.total.get(key, 0) or 0)
            except (TypeError, ValueError):
                line_total = 0

        # Normalise per-file counts and prepare list lines.
        normalised = []
        agg_code = 0
        agg_total = 0
        for fp, value in files.items():
            code, total = self._split_counts(value)
            normalised.append((fp, code, total))
            agg_code += code
            agg_total += total

        # Fall back to aggregated file counts if the counter's own totals are empty.
        if not code_total:
            code_total = agg_code
        if not line_total:
            line_total = agg_total

        # Rebuild lines cleanly.
        self.line_ids.unlink()
        vals = []
        for fp, code, total in sorted(normalised, key=lambda x: (-x[1], x[0])):
            vals.append((0, 0, {
                'file_path': self._relativize(fp, module_path),
                'code_lines': code,
                'total_lines': total,
            }))
        for fp, err in sorted(errors.items()):
            vals.append((0, 0, {
                'file_path': self._relativize(fp, module_path),
                'code_lines': 0,
                'total_lines': 0,
                'has_error': True,
                'error_message': str(err),
            }))

        self.write({
            'module_path': module_path,
            'total_code_lines': code_total,
            'total_line_count': line_total,
            'total_files': len(files),
            'total_errors': len(errors),
            'line_ids': vals,
        })
        return True

    @staticmethod
    def _relativize(file_path, base):
        if base and file_path.startswith(base):
            rel = file_path[len(base):].lstrip('/\\')
            return rel or file_path
        return file_path


class ModuleClocReportLine(models.TransientModel):
    _name = 'tbip.module.cloc.report.line'
    _description = 'Module CLOC Report Line'
    _order = 'code_lines desc, file_path'

    report_id = fields.Many2one(
        'tbip.module.cloc.report', required=True, ondelete='cascade',
    )
    file_path = fields.Char(string='File', readonly=True)
    code_lines = fields.Integer(string='Code Lines', readonly=True)
    total_lines = fields.Integer(string='Total Lines', readonly=True)
    has_error = fields.Boolean(string='Error', readonly=True, default=False)
    error_message = fields.Char(string='Error Details', readonly=True)
