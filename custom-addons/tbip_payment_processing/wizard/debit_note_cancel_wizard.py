from odoo import _, fields, models
from odoo.exceptions import UserError


class DebitNoteCancelWizard(models.TransientModel):
    _name = "debit.note.cancel.wizard"
    _description = "Debit Note Cancellation Wizard"

    move_id = fields.Many2one("account.move", required=True, ondelete="cascade")
    reason = fields.Text(string="Reason for Cancellation", required=True)

    def action_confirm_cancel(self):
        self.ensure_one()
        move = self.move_id
        if move.move_type != "in_refund" or move.state != "draft":
            raise UserError(_("Only a draft Debit Note can be cancelled here."))
        if not (self.reason or "").strip():
            raise UserError(_("Please enter a reason before cancelling."))
        move.write({"cancellation_reason": self.reason})
        move.button_cancel()
        return {"type": "ir.actions.act_window_close"}
