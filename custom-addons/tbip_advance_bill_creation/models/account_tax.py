from odoo import api, models,fields,_
from odoo.exceptions import ValidationError,UserError



class AccountTax(models.Model):
    _inherit = 'account.tax'

    bill_deduction_tax_id = fields.Many2one(
        'account.tax', string="Bill Deduction Tax", copy=False,
        domain="[('type_tax_use', '=', 'purchase'), ('amount', '<', 0)]",
        help="Negative tax added to vendor bill lines when this tax is paid through "
             "the separate Bill Tax voucher, so it does not add to the vendor payable.")
    
    @api.model
    def _get_bill_deduction_tax_group(self, company):
        Group = self.env['account.tax.group'].sudo()
        domain = [('name', '=', 'Bill Tax Deduction')]
        vals = {'name': 'Bill Tax Deduction'}
        if 'company_id' in Group._fields:
            domain.append(('company_id', '=', company.id))
            vals['company_id'] = company.id
        return Group.search(domain, limit=1) or Group.create(vals)

    def _get_bill_deduction_tax(self):
        """Mirrored negative tax; created the first time a tax is used on a bill."""
        self.ensure_one()
        # the deduction must be calculated on the line base only, never on the VAT itself
        flags = {'is_base_affected': False, 'include_base_amount': False}

        deduction = self.bill_deduction_tax_id
        if deduction:
            # repair taxes created before this fix
            if deduction.is_base_affected or deduction.include_base_amount:
                deduction.sudo().write(flags)
            return deduction

        if self.amount_type != 'percent' or self.price_include:
            raise UserError(_(
                "The tax %s cannot be mirrored automatically (only percentage taxes that are "
                "not price-included). Set its Bill Deduction Tax manually.", self.name))

        company = self.company_id
        product = company.bill_tax_product_id
        if not product:
            raise UserError(_("Please configure the Bill Tax Product in the company settings."))
        account = product.product_tmpl_id.with_company(company).get_product_accounts()['expense']
        if not account:
            raise UserError(_("Please configure the Expense Account on the product %s.",
                            product.display_name))

        deduction = self.sudo().copy({
            'name': _("Bill Deduction - %s", self.name),
            'amount': -self.amount,
            'tax_group_id': self._get_bill_deduction_tax_group(company).id,
            'bill_deduction_tax_id': False,
            **flags,
        })
        tax_lines = (deduction.invoice_repartition_line_ids | deduction.refund_repartition_line_ids
                    ).filtered(lambda r: r.repartition_type == 'tax')
        tax_lines.write({'account_id': account.id})
        self.sudo().bill_deduction_tax_id = deduction
        return deduction

    def write(self, vals):
        res = super().write(vals)
        if 'amount' in vals:   # keep the mirrors in step when a rate changes
            for tax in self.filtered('bill_deduction_tax_id'):
                tax.bill_deduction_tax_id.sudo().amount = -tax.amount
        return res