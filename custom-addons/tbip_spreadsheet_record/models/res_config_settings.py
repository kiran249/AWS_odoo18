# Copyright 2026 TechnoBrain Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

from .spreadsheet_record_config import PARAM_ENABLED


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    spreadsheet_record_enabled = fields.Boolean(
        string="Enable spreadsheets in models",
        config_parameter=PARAM_ENABLED,
    )
    spreadsheet_record_model_ids = fields.Many2many(
        "ir.model",
        relation="res_config_settings_spreadsheet_model_rel",
        string="Spreadsheet-enabled models",
        default=lambda self: self._default_spreadsheet_record_model_ids(),
        domain=lambda self: self.env["spreadsheet.record.config"]._model_domain(),
    )

    @api.model
    def _default_spreadsheet_record_model_ids(self):
        return self.env["spreadsheet.record.config"].sudo().search([]).model_id

    def set_values(self):
        was_enabled = self.env["spreadsheet.record.config"]._is_feature_enabled()
        super().set_values()
        Config = self.env["spreadsheet.record.config"].sudo().with_context(
            active_test=False
        )
        configs = Config.search([])
        wanted = self.spreadsheet_record_model_ids
        # Unselected models are archived, not deleted, so that their template
        # and default groups come back if they are selected again.
        configs.filtered(lambda c: c.active and c.model_id not in wanted).write(
            {"active": False}
        )
        configs.filtered(lambda c: not c.active and c.model_id in wanted).write(
            {"active": True}
        )
        existing = configs.model_id
        Config.create(
            [{"model_id": model.id} for model in wanted if model not in existing]
        )
        if was_enabled != self.spreadsheet_record_enabled:
            Config._clear_view_cache()

    def action_open_spreadsheet_record_configs(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "tbip_spreadsheet_record.spreadsheet_record_config_action"
        )