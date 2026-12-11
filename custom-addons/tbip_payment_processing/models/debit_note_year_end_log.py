from odoo import _, api, fields, models

# Odoo 18 `payment_state` of a posted document with an open balance:
# 'not_paid' = nothing reconciled yet, 'partial' = partly reconciled.
# 'in_payment' / 'paid' already carry a payment and are left alone.
YEAR_END_PAYMENT_STATES = ("not_paid", "partial")


class DebitNoteYearEndLog(models.Model):
    """History of the automatic year-end Debit Note settlement.
    """

    _name = "debit.note.year.end.log"
    _description = "Debit Note Year-End Settlement History"
    _order = "id desc"
    _log_access = False

    name = fields.Char(string="Debit Note", required=True, readonly=True)
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Debit Note Record",
        ondelete="set null",
        readonly=True,
    )
    date = fields.Date(string="Payment Date", readonly=True)
    state = fields.Selection(
        selection=[("done", "Done"), ("failed", "Failed")],
        string="Status",
        required=True,
        readonly=True,
    )
    message = fields.Char(string="Reason", readonly=True)

    # ------------------------------------------------------------------
    # Scheduled action
    # ------------------------------------------------------------------

    @api.model
    def _year_end_debit_note_domain(self, company, year_end):
        """Posted Debit Notes of `company` dated up to `year_end` that still
        have an open balance.
        """
        return [
            ("company_id", "=", company.id),
            ("move_type", "=", "in_refund"),
            ("is_payment_reversal", "=", True),
            ("state", "=", "posted"),
            ("payment_state", "in", YEAR_END_PAYMENT_STATES),
            ("amount_residual", ">", 0.0),
            ("date", "<=", year_end),
        ]

    @api.model
    def cron_auto_settle_year_end_debit_notes(self):
        """Pay every Debit Note still open at the end of the financial year
        (31 December for Laos), dated on the last day of that year.

        Each Debit Note runs in its own savepoint: a failure is rolled back,
        logged as 'Failed', and the next one is processed.
        """
        Move = self.env["account.move"]
        log_vals = []
        for company in self.env["res.company"].search([]):
            today = fields.Date.context_today(self.with_company(company))
            year_end = company.compute_fiscalyear_dates(today)["date_to"]
            debit_notes = Move.with_company(company).search(
                self._year_end_debit_note_domain(company, year_end),
                order="date, id",
            )
            for debit_note in debit_notes:
                log_vals.append(self._settle_debit_note(debit_note, year_end))
        # One batched INSERT for the whole run.
        if log_vals:
            self.create(log_vals)
        return True

    @api.model
    def _settle_debit_note(self, debit_note, payment_date):
        """Pay the open balance through the standard register-payment wizard,
        so the Pay button rules (journal / payment mode of the original
        payment, amount cap, justification) apply unchanged.

        Returns the history values; never raises.
        """
        vals = {
            "name": debit_note.name,
            "move_id": debit_note.id,
            "date": payment_date,
            "state": "done",
        }
        justification = _(
            "Automatic Debit Note settlement at financial year end (%s).",
            payment_date.strftime("%d-%m-%Y"),
        )
        try:
            with self.env.cr.savepoint():
                wizard = self.env["account.payment.register"].with_context(
                    active_model="account.move",
                    active_ids=debit_note.ids,
                ).create({
                    "payment_date": payment_date,
                    "debit_note_justification": justification,
                })
                wizard._create_payments()
        except Exception as error:  # noqa: BLE001 - logged, run continues
            # Drop cached values of the rolled-back work before moving on.
            self.env.invalidate_all()
            vals.update(state="failed", message=str(error)[:255])
        return vals

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_open_debit_note(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Debit Note"),
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "views": [(
                self.env.ref(
                    "tbip_payment_processing.view_move_form_tbip_payment_reversal"
                ).id,
                "form",
            )],
            "target": "current",
        }
