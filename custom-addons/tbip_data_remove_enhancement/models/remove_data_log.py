from odoo import _, api, fields, models


class TbipRemoveDataLog(models.Model):
    """Audit trail of every removal run (profiles andtbip_data_remove buttons)."""

    _name = "tbip.remove.data.log"
    _description = "Remove Data Log"
    _order = "date desc, id desc"

    name = fields.Char(required=True, readonly=True)
    date = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True)
    user_id = fields.Many2one("res.users", string="Run By", default=lambda self: self.env.user,
                              readonly=True)
    profile_id = fields.Many2one("tbip.remove.data.profile", string="Profile", ondelete="set null",
                                 readonly=True)
    state = fields.Selection([
        ("done", "Done"),
        ("partial", "Done with Errors"),
        ("failed", "Failed"),
    ], required=True, readonly=True)
    rows_deleted = fields.Integer(readonly=True)
    details = fields.Text(readonly=True)
    errors = fields.Text(readonly=True)

    @api.model
    def _tbip_new_stats(self):
        return {"rows": [], "errors": []}

    @api.model
    def _tbip_log_and_notify(self, title, stats, profile=False):
        """Store the run and return a notification action summarising it.

        The log is committed at once: the deletions it describes are already
        committed and cannot be rolled back.
        """
        rows = stats["rows"]
        errors = stats["errors"]
        total = sum(count for __, count in rows)
        if not errors:
            state = "done"
        elif rows:
            state = "partial"
        else:
            state = "failed"
        self.sudo().create({
            "name": title,
            "profile_id": profile.id if profile else False,
            "state": state,
            "rows_deleted": total,
            "details": "\n".join("%s: %s" % (label, count) for label, count in rows),
            "errors": "\n".join(errors),
        })
        self.env.cr.commit()
        if errors:
            message = _("%(rows)s rows deleted, %(count)s error(s):\n%(errors)s\n"
                        "See Settings > Technical > Data Removal > Logs.",
                        rows=total, count=len(errors), errors="\n".join(errors[:5]))
        else:
            message = _("%(rows)s rows deleted.", rows=total)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": "warning" if errors else "success",
                "sticky": bool(errors),
            },
        }
