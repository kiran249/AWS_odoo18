# -*- coding: utf-8 -*-
import logging
import os

from docutils.core import publish_parts

from odoo import api, fields, models, tools
from odoo.modules import get_module_path

_logger = logging.getLogger(__name__)

CHANGELOG_FILENAME = 'change_log.rst'


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    change_log_html = fields.Html(
        string='Change Log',
        compute='_compute_change_log_html',
        sanitize=False,
    )
    has_change_log = fields.Boolean(
        compute='_compute_change_log_html',
    )

    @api.depends('name')
    def _compute_change_log_html(self):
        for module in self:
            html, has_log = self._read_change_log(module.name)
            module.change_log_html = html
            module.has_change_log = has_log

    @staticmethod
    def _read_change_log(module_name):
        """Read ``change_log.rst`` from a module's directory and return
        (html_body, has_log).

        Returns ``(False, False)`` if the file is missing or unreadable so
        the form tab stays hidden via ``invisible="not has_change_log"``.
        """
        if not module_name:
            return False, False

        module_path = get_module_path(
            module_name, downloaded=False, display_warning=False
        )
        if not module_path:
            return False, False

        changelog_path = os.path.join(module_path, CHANGELOG_FILENAME)
        if not os.path.isfile(changelog_path):
            return False, False

        try:
            with tools.file_open(changelog_path, 'r') as f:
                rst_content = f.read()
            parts = publish_parts(
                source=rst_content,
                writer_name='html',
                settings_overrides={
                    'report_level': 5,
                    'halt_level': 5,
                    'embed_stylesheet': False,
                },
            )
            html_body = parts.get('html_body')
            if not html_body:
                return False, False
            return f'<div class="o_tbip_changelog">{html_body}</div>', True
        except Exception as e:
            _logger.warning(
                "Failed to parse %s for %s: %s",
                CHANGELOG_FILENAME, module_name, e,
            )
            return False, False
