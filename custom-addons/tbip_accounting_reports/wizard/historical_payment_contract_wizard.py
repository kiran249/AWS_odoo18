from odoo import api, fields, models
from lxml import etree


class HistoricalPaymentContractWizard(models.TransientModel):
    _name = "historical.payment.contract.wizard"
    _description = "Historical Payments Against Contract Report"

    wizard_state = fields.Selection(
        selection=[
            ("filter", "Filter"),
            ("preview", "Preview"),
        ],
        default="filter",
    )

    preview_html = fields.Html(string="Preview", readonly=True)
    date_from = fields.Date(string="Payment Date From")
    date_to = fields.Date(string="Payment Date To")

    partner_id = fields.Many2one(
        "res.partner",
        string="Vendor",
        domain=[("supplier_rank", ">", 0)],
    )

    contract_id = fields.Many2one(
        "purchase.order",
        string="Contract",
    )

    segment1 = fields.Many2one(
        "account.analytic.account",
        string="Organization",
    )

    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
            ("in_process", "In Process"),
            ("paid", "Paid"),
            ("rejected", "Rejected"),
            ("canceled", "Canceled"),
        ],
        string="Payment Status",
    )

    contract_domain = fields.Binary(compute="_compute_contract_domain")

    @api.depends('partner_id')
    def _compute_contract_domain(self):
        for rec in self:
            domain = [
                ('document_type', '=', 'contract'),
                ('state', '=', 'purchase'),
            ]

            if rec.partner_id:
                domain.append(('partner_id', '=', rec.partner_id.id))

            rec.contract_domain = domain

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        today = fields.Date.context_today(self)

        res.update({
            "date_from": today.replace(day=1),
            "date_to": today,
            "wizard_state": "filter",
        })

        return res

    # @api.onchange("partner_id") for making contract empty while vendor change
    # def _onchange_partner_id(self):
    #     self.contract_id = False

    def _prepare_domain(self):
        domain = [
            ("bill_id", "!=", False),
            ("bill_id.contract_id", "!=", False),
        ]

        if self.date_from:
            domain.append(("date", ">=", self.date_from))

        if self.date_to:
            domain.append(("date", "<=", self.date_to))

        if self.contract_id:
            domain.append(
                ("bill_id.contract_id", "=", self.contract_id.id)
            )

        if self.segment1:
            domain.append(
                ("bill_id.segment1", "=", self.segment1.id)
            )

        if self.state:
            domain.append(("state", "=", self.state))

        if self.partner_id:
            domain.append(
                ("partner_id", "=", self.partner_id.id)
            )

        return domain

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        user = self.env.user
        AnalyticPlan = self.env["account.analytic.plan"]
        AnalyticAccount = self.env["account.analytic.account"]

        plan = AnalyticPlan.search(
            [("segments", "=", "segment1")],
            limit=1,
        )

        if not plan:
            return res

        view_meta = res["views"].get("form")

        if not view_meta:
            return res

        arch_str = view_meta.get("arch")

        if not arch_str:
            return res

        try:
            arch = etree.fromstring(
                arch_str if isinstance(arch_str, bytes)
                else arch_str.encode("utf-8")
            )
        except Exception:
            return res

        allowed_values = getattr(
            user,
            "allowed_segment1_ids",
            AnalyticAccount,
        )

        allowed_ids = allowed_values.ids

        if allowed_ids:
            domain = (
                "[('id','child_of',%s),"
                "('block_entries','=',False)]"
                % allowed_ids
            )
        else:
            domain = (
                "[('plan_id','=',%s),"
                "('block_entries','=',False)]"
                % plan.id
            )

        label = plan.name or "Segment 1"

        for node in arch.xpath("//field[@name='segment1']"):
            node.set("string", label)
            node.set("domain", domain)

        view_meta["arch"] = etree.tostring(
            arch,
            encoding="unicode",
        )

        return res

    def _get_report_values(self):
        payments = self.env["account.payment"].search(
            self._prepare_domain(),
            order="date asc",
        )

        contracts = payments.mapped("bill_id.contract_id")
        vendors = payments.mapped("partner_id")
        organizations = payments.mapped("bill_id.segment1")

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
                    "pending_approval",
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
            "doc_ids": self.ids,
            "doc_model": self._name,
            "docs": self,
            "payments": payments,
            "contracts": contracts,
            "vendors": vendors,
            "organizations": organizations,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "partner_id": self.partner_id,
            "contract_id": self.contract_id,
            "segment1": self.segment1,
            "state": self.state,
            "total_amount": total_amount,
            "paid_amount": paid_amount,
            "approved_amount": approved_amount,
            "in_process_amount": in_process_amount,
            "pending_amount": pending_amount,
            "rejected_amount": rejected_amount,
            "canceled_amount": canceled_amount,
        }

    def action_preview(self):
        report_values = self._get_report_values()

        html = self.env["ir.ui.view"]._render_template(
            "tbip_accounting_reports.historical_payment_contract_report_preview",
            report_values,
        )

        self.write({
            "preview_html": html,
            "wizard_state": "preview",
        })

        return {
            "type": "ir.actions.act_window",
            "name": "Historical Payments Against Contract",
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }

    def action_print_pdf(self):
        return self.env.ref(
            "tbip_accounting_reports.action_historical_payment_contract_report_pdf"
        ).report_action(self)

    def action_back(self):
        self.write({
            "wizard_state": "filter",
            "preview_html": False,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }