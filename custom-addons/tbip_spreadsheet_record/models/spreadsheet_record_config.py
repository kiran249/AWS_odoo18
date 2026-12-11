# Copyright 2026 TechnoBrain Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

PARAM_ENABLED = "tbip_spreadsheet_record.enabled"

# Models where a "Spreadsheets" button makes no sense or could break the UI
EXCLUDED_MODELS = ("spreadsheet.", "ir.", "res.config", "base.", "bus.")


class SpreadsheetRecordConfig(models.Model):
    _name = "spreadsheet.record.config"
    _description = "Spreadsheet-enabled model"
    _order = "model"
    _rec_name = "model_id"

    model_id = fields.Many2one(
        "ir.model",
        required=True,
        ondelete="cascade",
        index=True,
        domain=lambda self: self._model_domain(),
    )
    model = fields.Char(
        "Technical Name", related="model_id.model", store=True, index=True
    )
    active = fields.Boolean(default=True)
    template_id = fields.Many2one(
        "spreadsheet.spreadsheet",
        string="Template",
        domain=[("res_model", "=", False)],
        help="New spreadsheets for this model start as a copy of this "
        "spreadsheet. Leave empty to start from a blank sheet.",
    )
    contributor_group_ids = fields.Many2many(
        "res.groups",
        relation="spreadsheet_record_config_contributor_group_rel",
        string="Default Editor Groups",
        help="Groups given write access on every new spreadsheet of this model.",
    )
    reader_group_ids = fields.Many2many(
        "res.groups",
        relation="spreadsheet_record_config_reader_group_rel",
        string="Default Reader Groups",
        help="Groups given read access on every new spreadsheet of this model.",
    )

    _sql_constraints = [
        ("model_uniq", "unique(model_id)", "This model is already configured."),
    ]

    @api.model
    def _model_domain(self):
        domain = [("transient", "=", False)]
        for prefix in EXCLUDED_MODELS:
            domain.append(("model", "not like", prefix + "%"))
        return domain

    # ------------------------------------------------------------------
    @api.model
    def _is_feature_enabled(self):
        param = self.env["ir.config_parameter"].sudo().get_param(PARAM_ENABLED)
        return param in ("True", "1", True)

    @api.model
    def _get_config(self, model_name):
        """Active configuration for a model, or empty recordset."""
        if not model_name or not self._is_feature_enabled():
            return self.browse()
        return self.sudo().search([("model", "=", model_name)], limit=1)

    @api.model
    def _clear_view_cache(self):
        # Form views are cached per model; the smart button is injected at
        # view-build time, so the cache must be dropped when the config changes.
        self.env.registry.clear_cache("templates")

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self._clear_view_cache()
        return records

    def write(self, vals):
        res = super().write(vals)
        if {"model_id", "active"} & set(vals):
            self._clear_view_cache()
        return res

    def unlink(self):
        res = super().unlink()
        self._clear_view_cache()
        return res