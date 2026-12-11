from odoo import fields, models,api,_
from odoo.exceptions import ValidationError
from odoo.tools import float_compare
from collections import defaultdict

class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    payment_milestone_ids = fields.One2many(
        'purchase.payment.milestone',
        'purchase_id',
        string='Payment Milestones',
        copy=True
    )
    
    advance_percentage = fields.Float(
        string="Advance Percentage",
        digits=(16, 2),
        help="Advance payment percentage."
    )
    recoupment_rate = fields.Float(
        string="Recoupment Rate (%)",
        digits=(16, 2),
        default=0.0,
        help="Percentage of each milestone amount to recover from the outstanding advance."
    )
 

    @api.onchange("procurement_plan_id")
    def _onchange_procurement_plan_id(self):
        if self.procurement_plan_id and self.procurement_plan_id.fiscal_year:
            fiscal_year = self.procurement_plan_id.fiscal_year

            self.start_date = fiscal_year.date_from
            self.end_date = fiscal_year.date_to
        else:
            self.start_date = False
            self.end_date = False

    @api.constrains('advance_percentage')
    def _check_advance_percentage(self):
        for rec in self:
            if rec.advance_percentage < 0.0:
                raise ValidationError(
                    _("Advance Percentage must be greater than 0.")
                )
            
    @api.constrains('advance_percentage', 'recoupment_rate')
    def _check_recoupment_rate(self):
        for rec in self:

            # Recoupment Rate is mandatory if Advance Percentage is set
            if rec.advance_percentage and rec.recoupment_rate <= 0.0:
                raise ValidationError(
                    _("Please set the Recoupment Rate.")
                )

            # Recoupment Rate cannot be negative
            if rec.recoupment_rate < 0.0:
                raise ValidationError(
                    _("Recoupment Rate cannot be negative.")
                )

            # Recoupment Rate cannot be less than Advance Percentage
            if rec.advance_percentage and rec.recoupment_rate < rec.advance_percentage:
                raise ValidationError(
                    _("Recoupment Rate cannot be less than the Advance Percentage.")
                )

    # def button_confirm(self):
        # print("=========================button")
        # for order in self:

        #     product_percentage = defaultdict(float)

        #     # Calculate milestone percentage per product
        #     for milestone in order.payment_milestone_ids:
        #         for product in milestone.product_ids:
        #             product_percentage[product.id] += milestone.percentage
        #             print("total=========================",product_percentage)
        #     # Check every PO product
        #     for line in order.order_line:
        #         product = line.product_id

        #         total_percentage = product_percentage.get(product.id, 0.0)
        #         print("total=========================",total_percentage)
        #         if total_percentage < 1.0:
        #             raise ValidationError(_(
        #                 "Cannot confirm Purchase Order.\n\n"
        #                 "Product '%s' has only %.0f%% milestone coverage. "
        #                 "Each product must have 100%% milestone allocation."
        #             ) % (
        #                 product.display_name,
        #                 total_percentage * 100
        #             ))
                
        # return super().button_confirm()
        
    def _check_is_milestone_achievement(self):
        for order in self:
            if order.document_type != 'contract':
                continue
            not_achieved = order.payment_milestone_ids.filtered(
                lambda m: not m.is_milestone_achieved)
            if not_achieved:
                raise ValidationError(_(
                    "Please check whether all milestone lines are achieved.\n\n"
                    "Not achieved:\n- %s"
                ) % "\n- ".join(not_achieved.mapped('name')))

    def _check_milestone_product_coverage(self):
        """Every product on the order must have 100% payment milestone allocation."""
        for order in self:
            if order.document_type != 'contract':
                continue
            product_percentage = defaultdict(float)

            # total milestone percentage per product
            for milestone in order.payment_milestone_ids:
                for product in milestone.product_ids:
                    product_percentage[product.id] += milestone.percentage

            # skip section and note lines, they have no product
            lines = order.order_line.filtered(lambda l: not l.display_type and l.product_id)

            for product in lines.mapped('product_id'):
                total = product_percentage.get(product.id, 0.0)
                if float_compare(total, 1.0, precision_digits=4) < 0:
                    raise ValidationError(_(
                        "Cannot request approval for this Purchase Order.\n\n"
                        "Product '%(product)s' has only %(percent).0f%% milestone coverage. "
                        "Each product must have 100%% milestone allocation.",
                        product=product.display_name,
                        percent=total * 100,
                    ))

  
    def _get_analytic_item_name(self, label, milestone=False):
        """[PO name] <milestone> - <label>, or [PO name] <label> without a milestone."""
        self.ensure_one()
        if milestone:
            return f"[{self.name}] {milestone.name} - {label}"
        return f"[{self.name}] {label}"
    
    def _create_tax_analytic_lines(self, line, base_amount, taxes, date, plan_map,
                                ref=False, milestone=False):
        """Create one analytic item per tax, like a vendor bill does.

        The tax is calculated on `base_amount` (milestone amount, or the line
        subtotal on the PO path), using the standard tax engine.
        """
        self.ensure_one()
        if not taxes or not base_amount:
            return self.env["account.analytic.line"]

        tax_data = taxes.compute_all(
            base_amount,
            currency=self.currency_id,
            quantity=1.0,
            product=line.product_id,
            partner=self.partner_id,
        )

        vals_list = []
        for tax_vals in tax_data["taxes"]:
            if not tax_vals["amount"]:
                continue
            tax = self.env["account.tax"].browse(tax_vals["id"])
            tax_label = f"{tax.amount:g}%" if tax.amount_type == "percent" else tax.name

            vals_list.append(
                self._prepare_encumbrance_vals(
                    line, plan_map,
                    name=self._get_analytic_item_name(tax_label, milestone),
                    ref=ref or False,
                    unit_amount=0.0,
                    amount=self._to_company_currency(tax_vals["amount"]),
                    date=date,
                    payment_milestone_id=milestone.id if milestone else False,
                    encumbrance_tax_id=tax.id
                )
            )
        return self.env["account.analytic.line"].create(vals_list)
    
    def _prepare_encumbrance_vals(self, line, plan_map, **extra_vals):
        self.ensure_one()
        vals = {
            "product_id": line.product_id.id,
            "partner_id": self.partner_id.id,
            "purchase_line_id": line.id,
            "general_account_id": line.budget_code_id.id,
            "is_encumbrance": True,
        }
        for i in range(1, 11):
            plan = plan_map.get(f"segment{i}")
            segment = getattr(line, f"segment{i}", False)
            if plan and segment:
                vals[plan._column_name()] = segment.id
        vals.update(extra_vals)
        return vals

    def _create_analytic_lines(self):
        """
        Create Encumbrance Analytic Items when the Purchase Order is Approved.

        In-Year and Multi-Year projects:
            - If payment milestones exist, create analytic items based on the
            payment milestone distribution.
            - If no payment milestones exist, use the PO-line based creation.

        Other project types:
            - Use the PO-line based creation.
        """
        threshold = float(
            self.env["ir.config_parameter"].sudo().get_param(
                "tbip_purchase_extension.threshold_limit", default=0.0
            )
        )
        plan_map = {
            plan.segments: plan
            for plan in self.env["account.analytic.plan"].search([("segments", "!=", False)])
        }

        for order in self:
            if order.project_type in ("in_year", "multi_year") and order.payment_milestone_ids:
                order._create_milestone_analytic_lines(
                    order.payment_milestone_ids, threshold, plan_map
                )
            else:
                for line in order.order_line.filtered(lambda l: l.product_id and l.segment1):
                    order._create_order_line_analytic(line, threshold, plan_map)       


    def _create_order_line_analytic(self, line, threshold, plan_map):
        self.ensure_one()
        if line.analytic_line_id or not self._is_above_threshold(line.price_subtotal, threshold):
            return

        line.analytic_line_id = self.env["account.analytic.line"].create(
            self._prepare_encumbrance_vals(
                line, plan_map,
                name=f"[{self.name}] PO Commitment",
                unit_amount=line.product_qty,
                amount=line.converted_subtotal,
                date=self.start_date,
            )
        )
        self._create_tax_analytic_lines(
            line, line.price_subtotal, line.taxes_id, self.start_date, plan_map,
        )

    def _create_milestone_analytic_lines(self, milestones, threshold, plan_map):
        """
        Create encumbrance analytic items from payment milestones.

        Used for both In-Year and Multi-Year projects.

        The threshold is evaluated against the total milestone
        amount for each year.
        """
        self.ensure_one()
        AnalyticLine = self.env["account.analytic.line"]

        # Threshold is checked against the total milestone amount of the year
        year_totals = defaultdict(float)
        for milestone in milestones:
            year_totals[milestone.schedule_date.year] += milestone.amount

        for milestone in milestones.sorted(lambda m: (m.schedule_date, m.id)):
            if milestone.analytic_line_id:
                continue    # already created
            if not self._is_above_threshold(year_totals[milestone.schedule_date.year], threshold):
                continue

            line = milestone.purchase_line_id
            milestone.analytic_line_id = AnalyticLine.create(
                self._prepare_encumbrance_vals(
                    line, plan_map,
                    name=self._get_analytic_item_name("PO Commitment", milestone),
                    ref=milestone.name,
                    unit_amount=line.product_qty * milestone.percentage / 100.0,
                    amount=self._to_company_currency(milestone.amount),
                    date=milestone.schedule_date,
                )
            )
            self._create_tax_analytic_lines(
                line, milestone.amount, milestone.taxes_id or line.taxes_id,
                milestone.schedule_date, plan_map,
                ref=milestone.name, milestone=milestone,
            )
