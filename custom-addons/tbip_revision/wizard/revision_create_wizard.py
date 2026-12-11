from odoo import _, api, fields, models
from odoo.exceptions import UserError


class RevisionCreateWizard(models.TransientModel):
    _name = "revision.create.wizard"
    _description = "Create Revision Wizard"

    res_model = fields.Char(string="Model", readonly=True)
    res_id = fields.Integer(string="Record", readonly=True)
    comment = fields.Text(string="Comment")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        res["res_model"] = self.env.context.get("active_model")
        res["res_id"] = self.env.context.get("active_id")
        return res

    def action_confirm(self):
        self.ensure_one()
        config = self.env["revision.config"]._get_for_model(self.res_model)
        if not config:
            raise UserError(
                _("Revision is not enabled for model '%s'.") % self.res_model
            )
        record = self.env[self.res_model].browse(self.res_id)
        return config.create_revision(record, comment=self.comment)
