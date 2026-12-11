from odoo import models, api
import datetime


class HistoricalPaymentContractReport(models.AbstractModel):

    _name = "report.tbip_accounting_reports.hist_payment_contract"
    _description = "Historical Payments Against Contract Report"

    @api.model
    def _get_report_values(self, docids, data=None):

        docs = self.env[
            "historical.payment.contract.wizard"
        ].browse(docids)

        if not docs:
            return {}

        wizard = docs[0]

        payments = self.env["account.payment"].search(
            wizard._prepare_domain(),
            order="date asc"
        )

        contract_lines = {}

        for payment in payments:
            contract = payment.bill_id.contract_id

            if contract not in contract_lines:
                contract_lines[contract] = []

            contract_lines[contract].append(payment)

        total_amount = sum(payments.mapped("amount"))

        paid_amount = sum(
            payments.filtered(
                lambda p: p.state == "paid"
            ).mapped("amount")
        )

        approved_amount = sum(
            payments.filtered(
                lambda p: p.state == "approved"
            ).mapped("amount")
        )

        in_process_amount = sum(
            payments.filtered(
                lambda p: p.state == "in_process"
            ).mapped("amount")
        )

        pending_amount = sum(
            payments.filtered(
                lambda p: p.state in [
                    "draft",
                    "pending_approval"
                ]
            ).mapped("amount")
        )

        rejected_amount = sum(
            payments.filtered(
                lambda p: p.state == "rejected"
            ).mapped("amount")
        )

        canceled_amount = sum(
            payments.filtered(
                lambda p: p.state == "canceled"
            ).mapped("amount")
        )

        return {

            "doc_ids": docids,

            "doc_model":
                "historical.payment.contract.wizard",

            "docs": docs,

            "wizard": wizard,

            "payments": payments,

            "contract_lines": contract_lines,

            "date_from": wizard.date_from,

            "date_to": wizard.date_to,

            "contract_id": wizard.contract_id,

            "segment1": wizard.segment1,

            "state": wizard.state,

            "total_amount": total_amount,

            "paid_amount": paid_amount,

            "approved_amount": approved_amount,

            "in_process_amount": in_process_amount,

            "pending_amount": pending_amount,

            "rejected_amount": rejected_amount,

            "canceled_amount": canceled_amount,

            # Required for preview rendering
            "datetime": datetime,

            "company": self.env.company,

        }