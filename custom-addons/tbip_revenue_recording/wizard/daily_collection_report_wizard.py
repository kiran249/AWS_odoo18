from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from lxml import etree


class DailyCollectionReportWizard(models.TransientModel):
    _name = "daily.collection.report.wizard"
    _description = "Daily Collections Report Wizard"

    

    date_from = fields.Date(
        string="Date From",
        required=True,
        default=fields.Date.context_today,
    )

    date_to = fields.Date(
        string="Date To",
        required=True,
        default=fields.Date.context_today,
    )

    source_type = fields.Selection(
        [
            ("treasury", "Manual Treasury"),
            ("tax_system", "TaxRIS / ASYCUDA"),
            ("bank", "Bank / Online"),
        ],
        string="Receipt Source",
    )

    journal_id = fields.Many2one(
        "account.journal",
        string="Collection Type",
    )

    payment_mode_id = fields.Many2one(
        "account.payment.mode",
        string="Receipt Mode",
    )

    segment1 = fields.Many2one(
        "account.analytic.account",
        string="Organization",
    )

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
        ],
        string="Receipt Status",
    )

    group_by = fields.Selection(
        [
            ("overall", "Overall"),
            ("payment", "Payment Method"),
            ("bank", "Bank"),
            ("department", "Department"),
            ("receipt_type", "Receipt Type"),
        ],
        default="overall",
        required=True,
    )

   

    preview_html = fields.Html(
        sanitize=False,
        readonly=True,
    )

    wizard_state = fields.Selection(
        [
            ("filter", "Filter"),
            ("preview", "Preview"),
        ],
        default="filter",
    )


    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views--------")
        form_meta = res['views'].get('form')
        if not form_meta:
            return res
        arch_str = form_meta.get('arch')
        if not arch_str:
            return res
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res

    
    def _prepare_domain(self):
        self.ensure_one()
        domain = []
        if self.date_from:
            domain.append(("date", ">=", self.date_from))

        if self.date_to:
            domain.append(("date", "<=", self.date_to))

        if self.source_type:
            domain.append(("source_type", "=", self.source_type))

        if self.payment_mode_id:
            domain.append(
                ("payment_mode_id", "=", self.payment_mode_id.id)
            )

        if self.journal_id:
            domain.append(
                ("journal_id", "=", self.journal_id.id)
            )

        if self.segment1:
            domain.append(
                ("segment1", "child_of", self.segment1.id)
            )

        if self.state:
            domain.append(
                ("state", "=", self.state)
            )

        return domain

   

    def _get_report_values(self):
        receipts = self.env["revenue.receipt"].search(
            self._prepare_domain(),
            order="date,name",
        )

        grouped = {}
        total_amount = 0.0
        currency_totals = {}

        for receipt in receipts:
            if self.group_by == "payment":

                group_name = (
                    receipt.payment_mode_id.display_name
                    if receipt.payment_mode_id
                    else "Others"
                )

            elif self.group_by == "bank":

                group_name = (
                    receipt.journal_id.display_name
                    if receipt.journal_id
                    else "Others"
                )

            elif self.group_by == "department":

                group_name = (
                    receipt.segment1.display_name
                    if receipt.segment1
                    else "Others"
                )

            elif self.group_by == "receipt_type":

                group_name = dict(
                    receipt._fields["source_type"].selection
                ).get(receipt.source_type) or "Others"

            else:
                group_name = "Collections"

            
            if group_name not in grouped:

                grouped[group_name] = {
                    "name": group_name,
                    "lines": [],
                    "subtotal": 0.0,
                    "currency_totals": {},
                }


            line = {

                "receipt_no": receipt.name,

                "date": receipt.date,

                "payer": (
                    receipt.partner_id.display_name
                    if receipt.partner_id
                    else ""
                ),

                "department": (
                    receipt.segment1.display_name
                    if receipt.segment1
                    else ""
                ),

                "payment_method": (
                    receipt.payment_mode_id.display_name
                    if receipt.payment_mode_id
                    else ""
                ),

                "bank": (
                    receipt.journal_id.display_name
                    if receipt.journal_id
                    else ""
                ),

                "source_type": dict(
                    receipt._fields["source_type"].selection
                ).get(receipt.source_type),

                "state": dict(
                    receipt._fields["state"].selection
                ).get(receipt.state),

                "amount": receipt.amount,

                "currency_name": receipt.currency_id.name,
                "currency_symbol": receipt.currency_id.symbol,
            }

            grouped[group_name]["lines"].append(line)
            grouped[group_name]["subtotal"] += receipt.amount
            total_amount += receipt.amount
            currency = receipt.currency_id

            if currency.id not in currency_totals:
                currency_totals[currency.id] = {
                    "currency_name": currency.name,
                    "currency_symbol": currency.symbol,
                    "total": 0.0,
                }

            currency_totals[currency.id]["total"] += receipt.amount
            group_currency = grouped[group_name]["currency_totals"]

            if currency.id not in group_currency:
                group_currency[currency.id] = {
                    "currency_name": currency.name,
                    "currency_symbol": currency.symbol,
                    "total": 0.0,
                }

            group_currency[currency.id]["total"] += receipt.amount

        # Convert dictionary to list for QWeb
        for group in grouped.values():
            group["currency_totals"] = list(group["currency_totals"].values())

        return {
            "wizard": self,
            "receipts": receipts,
            "groups": list(grouped.values()),
            "currency_totals": list(currency_totals.values()),
            "total_amount": total_amount,
            "date_from": self.date_from,
            "date_to": self.date_to,
        }

   
    def action_preview(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise ValidationError(
                _("Date From cannot be greater than Date To.")
            )
        values = self._get_report_values()
        self.preview_html = self.env["ir.qweb"]._render(
            "tbip_revenue_recording.daily_collection_report_preview",
            values,
        )
        self.wizard_state = "preview"
        return self._reopen_action()

   

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref(
            "tbip_revenue_recording.action_daily_collection_report_pdf"
        ).report_action(self)


    def action_back(self):
        self.ensure_one()
        self.wizard_state = "filter"
        return self._reopen_action()

    

    def _reopen_action(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Daily Collections Report"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }