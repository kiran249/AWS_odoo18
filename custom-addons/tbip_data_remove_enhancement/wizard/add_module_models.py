from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class TbipRemoveDataAddModels(models.TransientModel):
    """Add the models of one or more modules to a removal profile."""

    _name = "tbip.remove.data.add.models"
    _description = "Add Models from Modules"

    profile_id = fields.Many2one("tbip.remove.data.profile", required=True, ondelete="cascade")
    module_ids = fields.Many2many("ir.module.module", string="Modules",
                                  domain=[("state", "=", "installed")])
    defined_only = fields.Boolean(
        string="Only Models Defined by the Modules", default=True,
        help="Leave out the models the modules only extend (account.move, res.partner, ...).")
    model_ids = fields.Many2many("ir.model", string="Models", compute="_compute_model_ids",
                                 store=True, readonly=False)

    @api.depends("module_ids", "defined_only")
    def _compute_model_ids(self):
        IrModel = self.env["ir.model"].sudo()
        for wizard in self:
            names = wizard.module_ids.mapped("name")
            if not names:
                wizard.model_ids = False
                continue
            model_ids = self.env["ir.model.data"].sudo().search([
                ("model", "=", "ir.model"), ("module", "in", names),
            ]).mapped("res_id")
            records = IrModel.browse(model_ids).filtered(lambda m: not m.transient)
            selected = IrModel
            for record in records:
                if record.model not in self.env:
                    continue
                model = self.env[record.model]
                if model._abstract or not model._auto:
                    continue
                if wizard.defined_only and model._original_module not in names:
                    continue
                selected |= record
            already = wizard.profile_id.line_ids.mapped("model_id")
            wizard.model_ids = selected - already

    def action_add(self):
        self.ensure_one()
        if not self.model_ids:
            raise UserError(_("Select at least one model."))
        last = max(self.profile_id.line_ids.mapped("sequence") or [0])
        existing = self.profile_id.line_ids.mapped("model_id")
        commands = [
            Command.create({"model_id": model.id, "sequence": last + index * 10})
            for index, model in enumerate(self.model_ids.sorted("model"), start=1)
            if model not in existing
        ]
        self.profile_id.write({"line_ids": commands})
        self.profile_id.action_auto_order()
        return {"type": "ir.actions.act_window_close"}
