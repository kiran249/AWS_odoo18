from odoo import fields, models,api,_


class RevenueCollectionLine(models.Model):
    _name = "revenue.collection.line"
    _description = "Revenue Collection Line"

    move_id = fields.Many2one(
        "account.move",
        string="Journal Entry",
        required=True,
        ondelete="cascade",
    )

    account_id = fields.Many2one(
        "account.account",
        string="Account",
        required=True,
    )

    segment1 = fields.Many2one('account.analytic.account',)
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')


    label = fields.Char(
        string="Label",
    )

    domain_segment1 = fields.Char(
        compute="_compute_segment1_domain",
        store=False,
    )
    
    currency_id = fields.Many2one(
        "res.currency",
        related="move_id.currency_id",
        store=True,
        readonly=True,
    )

    amount = fields.Monetary(
        string="Amount",
        currency_field="currency_id",
        required=True,
        default=0.0,
    )
    refund_reason = fields.Selection(
        [
            ("duplicate_billing", "Duplicate Billing / Duplicate Payment"),
            ("pricing_error", "Pricing Error"),
            ("incorrect_invoice_amount", "Incorrect Invoice Amount"),
            ("billing_error", "Billing Error"),
            ("tax_calculation_error", "Tax Calculation Error"),
            ("discount_not_applied", "Discount Not Applied"),
            ("others", "Others"),
        ],
        string="Refund Reason",
    )

    remarks = fields.Text(
        string="Remarks",translate=True,
    )

    account_domain = fields.Char(
        compute="_compute_account_domain",
    )

    @api.depends(
    "move_id.revenue_type",
    "segment1", "segment2", "segment3", "segment4", "segment5",
    "segment6", "segment7", "segment8", "segment9", "segment10",
    )
    def _compute_account_domain(self):
        for rec in self:
            if rec.move_id.revenue_type == "receive":
                rec.account_domain = "[('account_type', '=', 'income')]"
            elif rec.move_id.revenue_type == "refund":
                print("refund=====================================================================")
                rec.account_domain = rec._get_refund_account_domain()
            else:
                rec.account_domain = "[]"

    
    def _get_segment_ids(self):
       
        ids = []
        for i in range(1, 11):
            segment = getattr(self, f'segment{i}')
            if segment:
                ids.append(segment.id)
        return ids

    def _get_refund_account_domain(self):
        selected_segments = {
            seg.id
            for seg in [
                self.segment1, self.segment2, self.segment3, self.segment4,
                self.segment5, self.segment6, self.segment7, self.segment8,
                self.segment9, self.segment10,
            ]
            if seg
        }

        if not selected_segments:
            return str([('id', '=', 0)])

        account_ids = []

        move_lines = self.env['account.move.line'].search([
            ('analytic_distribution', '!=', False),
        ])

        for move_line in move_lines:
            distribution = move_line.analytic_distribution or {}
            distribution_ids = set()

            for key in distribution.keys():
                distribution_ids.update(
                    int(analytic_id.strip())
                    for analytic_id in key.split(",")
                )


            # Exact match
            print("==================================================des",distribution_ids,selected_segments)
            if distribution_ids == selected_segments:

                account_ids.append(move_line.account_id.id)
                print("====================acc",account_ids)

        account_ids = list(set(account_ids))

        if not account_ids:
            return str([('id', '=', 0)])

        return str([('id', 'in', account_ids)])
    @api.onchange("move_id")
    def _onchange_move_id(self):
        for line in self:
            if line.move_id:
                for i in range(1, 11):
                    field_name = f"segment{i}"
                    setattr(line, field_name, getattr(line.move_id, field_name))
    @api.constrains("move_id,revenue_type", "refund_reason", "remarks")
    def _check_refund_reason(self):
        for rec in self:
            if rec.move_id.revenue_type != "refund":
                continue

            if not rec.refund_reason:
                raise ValidationError(_("Refund Reason is required."))

            if rec.refund_reason == "others" and not rec.remarks:
                raise ValidationError(
                    _("Remarks is required when Refund Reason is 'Others'.")
                )
    @api.depends("move_id.segment1")
    def _compute_segment1_domain(self):
        for rec in self:
            if rec.move_id.segment1:
                
                
                rec.domain_segment1 = str([
                    ("id", "child_of", rec.move_id.segment1.id),
                    ("block_entries", "=", False),
                ])
                print("=======================================dom1",rec.domain_segment1)
            else:
                rec.domain_segment1 = str([
                    ("block_entries", "=", False),
                ])