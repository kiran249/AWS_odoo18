from odoo import Command, fields, models


class HardLockAuditDocumentWizard(models.TransientModel):
    _name = "hard.lock.audit.document.wizard"
    _description = "Hard Lock Financial Audit Statement Upload"

    hard_lock_id = fields.Many2one(
        "account.hard.lock",
        string="Hard Lock",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    audit_document_ids = fields.Many2many(
        "ir.attachment",
        "hard_lock_audit_document_wizard_rel",
        column1="wizard_id",
        column2="attachment_id",
        string="Upload File",
        required=True,
    )

    def action_confirm(self):
        self.ensure_one()
        self._save_audit_documents()
        return self._action_after_confirm()

    def _save_audit_documents(self):
        """Save the wizard documents on the Hard Lock record."""
        self.ensure_one()
        hard_lock = self.hard_lock_id
        # Files uploaded here are linked to the wizard: move them to the
        # Hard Lock record so they stay accessible after the wizard is gone.
        new_documents = self.audit_document_ids.filtered(
            lambda a: a.res_model != hard_lock._name or a.res_id != hard_lock.id
        )
        if new_documents:
            new_documents.write({"res_model": hard_lock._name, "res_id": hard_lock.id})
        hard_lock.write({
            "audit_document_ids": [Command.set(self.audit_document_ids.ids)],
        })

    def _action_after_confirm(self):
        """Hook: extended by the Hard Lock tier validation module."""
        return {"type": "ir.actions.act_window_close"}
