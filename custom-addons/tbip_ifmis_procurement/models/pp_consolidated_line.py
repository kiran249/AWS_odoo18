from odoo import models, fields, api
from odoo.exceptions import UserError

class ProcurementPlanConsolLine(models.Model):
    _name = "procurement.plan.consol.line"
    _description = "Procurement Plan Consol Line"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    plan_consol_id = fields.Many2one('procurement.plan.consolidated', string="Procurement Plan", required=True, ondelete="cascade")
    sno = fields.Integer(string="SL.No")
    category = fields.Selection(
        selection=[
            ('consu', 'Goods'),
            ('service', 'Service'),
            ('works', 'Works'),
        ],
        string="Product Type"
    )
    categ_id = fields.Many2one(
    "product.category",
    string="Product Category",
)
    product_id = fields.Many2one("product.product", string="Product",required=True, tracking=True)
    description = fields.Text(string="Description")
    uom_id = fields.Many2one("uom.uom", string="Unit of Measure",  readonly=True)
    qty = fields.Float(string="Quantity", default=1.0, tracking=True)
    currency_id = fields.Many2one("res.currency", string="Currency", required=True,
                    default=lambda self: self.env.company.currency_id.id)
    
    price_unit = fields.Monetary( string="Est. Unit Price",
       								tracking=True,currency_field='currency_id' )
    mon1 = fields.Float(string='Mon-1')
    mon2 = fields.Float(string='Mon-2')
    mon3 = fields.Float(string='Mon-3')
    mon4 = fields.Float(string='Mon-4')
    mon5 = fields.Float(string='Mon-5')
    mon6 = fields.Float(string='Mon-6')
    mon7 = fields.Float(string='Mon-7')
    mon8 = fields.Float(string='Mon-8')
    mon9 = fields.Float(string='Mon-9')
    mon10 = fields.Float(string='Mon-10')
    mon11 = fields.Float(string='Mon-11')
    mon12 = fields.Float(string='Mon-12')
    total = fields.Monetary(string="Total", compute="_compute_total", store=True)
    coa_segment = fields.Char(string="COA Segment")
    required_by = fields.Date(string="Required By")
    responsible_id = fields.Many2one("res.users", string="Responsible")
    # type = fields.Selection(related='plan_id.type', store=True)
    consolidated_ids = fields.Many2many(
        'procurement.plan.line',
        'proc_plan_line_consol_rel',
        'plan_line_id',
        'consol_line_id',
        string="Consolidated From Consol"
    )

    @api.depends('mon1', 'mon2', 'mon3', 'mon4', 'mon5', 'mon6',
             'mon7', 'mon8', 'mon9', 'mon10', 'mon11', 'mon12', 'price_unit')
    def _compute_total(self):
        for line in self:
            total_qty = sum([
                line.mon1, line.mon2, line.mon3, line.mon4, line.mon5, line.mon6,
                line.mon7, line.mon8, line.mon9, line.mon10, line.mon11, line.mon12
            ])
            line.qty = total_qty
            line.total = total_qty * line.price_unit

    def action_view_source_lines(self):
        self.ensure_one()
        return {
            'name': 'Source Department Lines',
            'type': 'ir.actions.act_window',
            'res_model': 'procurement.plan.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.consolidated_ids.ids)],
            'target': 'current',
        }

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for line in self:
            if line.product_id:
                line.uom_id = line.product_id.uom_id.id
                line.description = line.product_id.name
                line.price_unit = line.product_id.standard_price