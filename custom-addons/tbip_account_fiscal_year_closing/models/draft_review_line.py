from odoo import models, fields


class AccountDraftReviewLine(models.Model):
    _name = "account.draft.review.line"
    _description = "Draft Entry Review Line"

    review_id = fields.Many2one(
        "account.draft.review",
        string="Review",
        ondelete="cascade",
    )

    selected = fields.Boolean(
        string="Select",
        default=False,
    )

    move_id = fields.Many2one(
        "account.move",
        string="Journal Entry",
        required=True,
        readonly=True,
    )

    name = fields.Char(
        related="move_id.name",
        string="Entry",
        readonly=True,
    )

    date = fields.Date(
        related="move_id.date",
        string="Date",
        readonly=True,
    )

    journal_id = fields.Many2one(
        related="move_id.journal_id",
        string="Journal",
        readonly=True,
    )

    partner_id = fields.Many2one(
        related="move_id.partner_id",
        string="Partner",
        readonly=True,
    )

    ref = fields.Char(
        related="move_id.ref",
        string="Reference",
        readonly=True,
    )

    amount_total = fields.Monetary(
        related="move_id.amount_total",
        string="Amount",
        readonly=True,
    )

    currency_id = fields.Many2one(
        related="move_id.currency_id",
        readonly=True,
    )

    state = fields.Selection(
        related="move_id.state",
        string="Status",
        readonly=True,
    )


    def action_open_move(self):
        self.ensure_one()

        return {
            "type": "ir.actions.act_window",
            "name": "Journal Entry",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }