from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PublicDepositRefundWizard(models.TransientModel):
    _name = "public.deposit.refund.wizard"
    _description = "Public Deposit Refund Wizard"

    deposit_id = fields.Many2one(
        "public.deposit",
        required=True,
        readonly=True,
    )

    currency_id = fields.Many2one(
        related="deposit_id.currency_id",
        readonly=True,
    )

    remaining_amount = fields.Monetary(
        related="deposit_id.remaining_amount",
        readonly=True,
    )

    refund_amount = fields.Monetary(
        required=True,
        currency_field="currency_id",
    )


    def action_refund(self):
        self.ensure_one()

        deposit = self.deposit_id

        if self.refund_amount <= 0:
            raise ValidationError(_("Refund amount must be greater than zero."))

        if self.refund_amount > deposit.remaining_amount:
            raise ValidationError(
                _("Refund amount cannot exceed the remaining amount.")
            )

        product = self.env["product.product"].search(
            [("product_tmpl_id.is_public_deposit", "=", True)],
            limit=1,
        )

        if not product:
            raise ValidationError(
                _("Please configure a Public Deposit Service product.")
            )

        if not deposit.deposit_type_id.credit_account_id:
            raise ValidationError(
                _("Please configure the Credit Account on the Deposit Type.")
            )
        # refund_bill_type = self.env["bill.type"].search(
        #     [("bill_type", "=", "refund")],
        #     limit=1,
        # )

        # if not refund_bill_type:
        #     raise ValidationError(
        #         _("Refund Bill Type is not configured.")
        #     )
        company = deposit.journal_id.company_id
        company_currency = company.currency_id
        receipt_currency = deposit.currency_id

        exchange_rate = receipt_currency._get_conversion_rate(
            receipt_currency,
            company_currency,
            company,
            deposit.date,
        )
        bill = self.env["account.move"].create({
            "move_type": "in_refund",
            "partner_id": deposit.partner_id.id,
            "treasury_type":deposit.journal_id.treasury_type,
            "segment1": deposit.segment1.id,
            # "bill_type_id": refund_bill_type.id,
            "invoice_date": fields.Date.context_today(self),
            "exchange_rate": exchange_rate,
            "currency_id": receipt_currency.id,
            
            "invoice_line_ids": [
                (0, 0, {
                    "product_id": product.id,
                    "name": deposit.name,
                    "quantity": 1.0,
                    "price_unit": self.refund_amount,
                    "account_id": deposit.deposit_type_id.credit_account_id.id,
                    "real_account_id": deposit.deposit_type_id.credit_account_id.id,
                    "tax_ids": [(5, 0, 0)],
                }),
            ],
        })

        bill.action_post()

        deposit.write({
            "refunded_amount": deposit.refunded_amount + self.refund_amount,
            "refund_count": deposit.refund_count + 1,
            "refund_bill_ids": [(4, bill.id)],
        })

        deposit._update_deposit_status()

        # if deposit.remaining_amount <= 0:
        #     deposit.deposit_status = "refunded"
        # else:
        #     deposit.deposit_status = "refund_bill_created"

        deposit._notify_creator_and_reviewers(
            subject=_("Deposit %s refunded") % deposit.name,
            body=_(
                "Refund Bill %s of %s has been created for deposit %s. "
                "Remaining amount: %s."
            ) % (
                bill.name,
                self.refund_amount,
                deposit.name,
                deposit.remaining_amount,
            ),
        )

        return {
            "type": "ir.actions.act_window_close",
        }

    