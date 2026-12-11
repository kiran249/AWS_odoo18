from odoo import models, _


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    def action_rerun_reconcile(self):
        """Re-run the automatic reconciliation on the SELECTED statement lines.

        Use case: a line didn't match a bill/invoice on import; after you fix
        the bill / reconcile model / partner / currency, select the line(s)
        here and rerun -> only these records are processed again.

        It reuses the OCA auto-reconcile flow (``_auto_reconcile``), which:
          * skips already-reconciled lines,
          * groups the selected lines by journal,
          * applies the auto-validate reconcile models,
          * posts the reconciliation when a match balances.
        """
        # Only lines that are not yet reconciled can be (re)matched.
        to_process = self.filtered(lambda line: not line.is_reconciled)
        total_selected = len(self)
        candidates = len(to_process)

        if to_process:
            # Run auto-reconcile ONLY on the selected, unreconciled lines.
            to_process._auto_reconcile()

        # After the run, see how many of the candidates became reconciled.
        reconciled_now = to_process.filtered(lambda line: line.is_reconciled)

        message = _(
            "Rerun finished.\n"
            "- Selected lines: %(total)s\n"
            "- Eligible (not reconciled): %(eligible)s\n"
            "- Reconciled now: %(done)s\n"
            "- Still unmatched: %(left)s"
        ) % {
            "total": total_selected,
            "eligible": candidates,
            "done": len(reconciled_now),
            "left": candidates - len(reconciled_now),
        }

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Rerun Reconcile"),
                "message": message,
                "type": "success" if reconciled_now else "warning",
                "sticky": False,
            },
        }