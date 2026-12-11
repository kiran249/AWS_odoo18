from odoo import api, fields, models, _



class BudgetType(models.Model):
    _name = "budget.type"
    _description = "Budget Type"
    _rec_name= "name"
    _inherit = ["mail.thread","auth.document.mixin"]
    
    
    sequence = fields.Integer(string="Sequence",default=lambda self: self._get_next_seq())
    name=fields.Char(string="Name",translate=True)
    account_chapter_ids=fields.Many2many('account.chapter',string="Allowed Sub Groups")
    segment_id=fields.Many2one('account.analytic.plan',string="Segment")
    segment_control = fields.Selection([
        ('set', 'Set'),
        ('not_set','Not Set')],'Segment Control')
    
    segment_summary = fields.Char(
        string="Segment Control Summary",
        compute="_compute_segment_summary"
    )
    ceiling_type = fields.Selection(
        selection=[
            ('tax', 'Tax'),
            ('non_tax', 'Non-Tax'),
            ('centrally_managed', 'Centrally Managed Revenues'),
            ('recurrent_expenditure', 'Recurrent Expenditure'),
            ('capital_expenditure', 'Capital Expenditure'),
            ('centrally_managed_expenses', 'Centrally Managed Expenses'),
        ],
        string="Ceiling Type - Config",
        store=True
    )
    budget_ceiling_type_ids = fields.Many2many(
        'budget.ceiling.type',
        string="Ceiling Type"
    )

    show_in = fields.Selection(
        selection=[
            ('general_budget', 'Resource Envelope'),
            ('extra_budgetary_funds', 'Extra Budgetary Funds'),
            ('technical_budget', 'Technical Budget'),
        ],
        string="Show In",
        store=True
    )

    include_in_debt_template = fields.Boolean(
        string='Include in Debt Template',
        default=False,
        help='When enabled, planning lines of this budget type are exported/imported '
            'through the DMFAS Data template instead of the Resource Envelope template.',
    )
    
    def _get_next_seq(self):
        last_record = self.search([('sequence', '>', 0)], order="sequence desc", limit=1)
        return (last_record.sequence or 0) + 1 if last_record else 1



    
    
    @api.depends('segment_id', 'segment_control')
    def _compute_segment_summary(self):
        for rec in self:
            
            if not rec.segment_id:
                rec.segment_summary = "All Transactions with all segments are considered."
                      
            elif rec.segment_control == 'set':
                rec.segment_summary = (
                    f"All Transactions in which {rec.segment_id.name} segment is set are considered."
                )
                      
            elif rec.segment_control == 'not_set':
                rec.segment_summary = (
                    f"All Transactions in which {rec.segment_id.name} segment is not set are considered."
                )
            
            else:
                rec.segment_summary = False

    
    
    