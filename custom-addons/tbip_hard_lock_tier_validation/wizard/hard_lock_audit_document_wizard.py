from odoo import models


class HardLockAuditDocumentWizard(models.TransientModel):
    _inherit = "hard.lock.audit.document.wizard"

    def _action_after_confirm(self):
        """Continue the Hard Lock final approval once documents are saved."""
        return self.hard_lock_id.with_context(
            hard_lock_audit_confirmed=True
        ).validate_tier()
