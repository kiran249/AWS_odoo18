from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"
    
    
    purchase_line_id = fields.Many2one(
        'purchase.order.line',
        string="Purchase Order Line",
        ondelete='cascade',
        index=True,
    )
    payment_milestone_id = fields.Many2one(
        "purchase.payment.milestone", ondelete="cascade", index=True)
    encumbrance_tax_id = fields.Many2one("account.tax", ondelete="set null")
    reversal_of_id = fields.Many2one(
        "account.analytic.line", ondelete="restrict", index=True, copy=False)
    reversal_ids = fields.One2many("account.analytic.line", "reversal_of_id")
    
    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        """Passing Readonly Attribute to all Segment Fields Generated"""
        arch, view = super()._get_view(
            view_id=view_id,
            view_type=view_type,
            **options
        )
        if view_type != 'form':
            return arch, view
        plans = self.env['account.analytic.plan'].search([])
        for plan in plans:
            field_name = plan._column_name()
            for node in arch.xpath(f"//field[@name='{field_name}']"):
                node.set("readonly", "1")
        return arch, view