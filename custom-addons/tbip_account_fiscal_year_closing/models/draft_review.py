from odoo import models, fields


class AccountDraftReview(models.Model):
    _name = "account.draft.review"
    _description = "Draft Entries Review"
    _order = "create_date desc"

    name = fields.Char(
        string="Reference",
        default="Draft Entries Review",
        readonly=True,
    )

    review_type = fields.Selection(
        selection=[
            ("all", "All"),
            ("sale", "Revenue"),
            ("purchase", "Procurement"),
            ("bank", "Bank"),
            ("cash", "Cash"),
            ("general", "General"),
        ],
        string="Review Type",
        default="all",
        required=True,
    )

    journal_id = fields.Many2one(
        "account.journal",
        string="Journal",
    )

    partner_id = fields.Many2one(
        "res.partner",
        string="Partner",
    )

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
    )

    date_from = fields.Date(
        string="Date From"
    )

    date_to = fields.Date(
        string="Date To"
    )

    line_ids = fields.One2many(
        "account.draft.review.line",
        "review_id",
        string="Draft Entries",
    )

    total_entries = fields.Integer(
        compute="_compute_totals"
    )

    selected_entries = fields.Integer(
        compute="_compute_totals"
    )

    selected_amount = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
    )

    currency_id = fields.Many2one(
        related="company_id.currency_id"
    )


    def _compute_totals(self):
        for record in self:
            selected = record.line_ids.filtered(
                lambda x: x.selected
            )

            record.total_entries = len(record.line_ids)

            record.selected_entries = len(selected)

            record.selected_amount = sum(
                selected.mapped("amount_total")
            )


    def action_search(self):
        self.ensure_one()

        domain = [
            ("state", "=", "draft"),
            ("move_type", "in", [
                "entry",
                "out_invoice",
                "in_invoice",
                "out_refund",
                "in_refund",
            ]),
        ]

        if self.company_id:
            domain.append(
                ("company_id", "=", self.company_id.id)
            )

        if self.journal_id:
            domain.append(
                ("journal_id", "=", self.journal_id.id)
            )

        if self.partner_id:
            domain.append(
                ("partner_id", "=", self.partner_id.id)
            )

        if self.date_from:
            domain.append(
                ("date", ">=", self.date_from)
            )

        if self.date_to:
            domain.append(
                ("date", "<=", self.date_to)
            )

        if self.review_type != "all":

            journals = self.env[
                "account.journal"
            ].search([
                (
                    "type",
                    "=",
                    self.review_type
                )
            ])

            domain.append(
                (
                    "journal_id",
                    "in",
                    journals.ids
                )
            )


        moves = self.env[
            "account.move"
        ].search(domain)


        self.line_ids.unlink()

        self.line_ids = [
            (
                0,
                0,
                {
                    "move_id": move.id,
                }
            )
            for move in moves
        ]


    def action_select_all(self):

        self.line_ids.write({
            "selected": True
        })


    def action_unselect_all(self):

        self.line_ids.write({
            "selected": False
        })


    def action_post_selected(self):

        moves = self.line_ids.filtered(
            "selected"
        ).mapped(
            "move_id"
        )

        moves.action_post()


    def action_cancel_selected(self):

        moves = self.line_ids.filtered(
            "selected"
        ).mapped(
            "move_id"
        )

        moves.button_cancel()