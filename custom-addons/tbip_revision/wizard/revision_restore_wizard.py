from odoo import _, api, fields, models
from odoo.exceptions import UserError


class RevisionRestoreWizard(models.TransientModel):
    _name = "revision.restore.wizard"
    _description = "Restore Revision Wizard"

    res_model = fields.Char(string="Model", readonly=True)
    res_id = fields.Integer(string="Record", readonly=True)
    comment = fields.Text(string="Comment")
    has_conflict = fields.Boolean(compute="_compute_conflicts")
    conflict_ids = fields.Char(compute="_compute_conflicts")
    conflict_message = fields.Html(compute="_compute_conflicts")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        res["res_model"] = self.env.context.get("active_model")
        res["res_id"] = self.env.context.get("active_id")
        return res

    def _get_config(self):
        config = self.env["revision.config"]._get_for_model(self.res_model)
        if not config:
            raise UserError(
                _("Revision is not enabled for model '%s'.") % self.res_model
            )
        return config

    @api.depends("res_model", "res_id")
    def _compute_conflicts(self):
        for wiz in self:
            wiz.has_conflict = False
            wiz.conflict_ids = ""
            wiz.conflict_message = ""
            if not wiz.res_model or not wiz.res_id:
                continue
            config = self.env["revision.config"]._get_for_model(wiz.res_model)
            if not config:
                continue
            record = self.env[wiz.res_model].browse(wiz.res_id)
            conflicts = config._conflicts_for(record)
            if not conflicts:
                continue
            names = ", ".join(
                "<b>%s</b>" % c[config.name_field] for c in conflicts
            )
            wiz.has_conflict = True
            wiz.conflict_ids = ",".join(str(i) for i in conflicts.ids)
            wiz.conflict_message = _(
                '<div class="alert alert-warning" role="alert">'
                '<i class="fa fa-exclamation-triangle"></i> '
                "<strong>Warning:</strong> The following active record(s) "
                "conflict and will be <strong>archived</strong> if you "
                "proceed: %s</div>"
            ) % names

    def action_confirm_restore(self):
        self.ensure_one()
        config = self._get_config()
        # Browse with active_test=False so archived records are visible
        record = self.env[self.res_model].with_context(active_test=False).browse(self.res_id)
        # Do not pass conflict_ids — let config.restore() call _conflicts_for()
        # fresh so the full family-based detection is used.
        return config.restore(record, comment=self.comment)
