from odoo import models, fields, api


class BudgetMacroIndicator(models.Model):
    _name = "budget.macro.indicator"
    _description = "Budget Macro Indicator"
    _order = "sequence, code"

    sequence = fields.Integer(string="Sequence", required=True)
    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Name", required=True,translate=True)

    indicator_type = fields.Selection([
        ('percentage', 'Percentage'),
        ('integer', 'Integer'),
        ('value', 'Value'),
        ('text', 'Text'),
    ], string="Type", required=True, default='percentage')


    active = fields.Boolean(default=True)


class BudgetPlanningMacroLine(models.Model):
    _name = "budget.planning.macro.line"
    _description = "Budget Planning Macro Indicator Line"

    planning_id = fields.Many2one(
        'budget.planning',
        string="Budget Planning",
        ondelete='cascade',
        required=True
    )
    indicator_id = fields.Many2one(
        'budget.macro.indicator',
        string="Indicator",
        required=True
    )

    code = fields.Char(related='indicator_id.code', store=True, readonly=True)
    type = fields.Selection(
        related='indicator_id.indicator_type',
        string="Type",
        store=True,
        readonly=True
    )

    # Yearly values (FY-2 to FY+2)
    fy_minus_2 = fields.Char(string="FY-2")
    fy_minus_1 = fields.Char(string="FY-1")
    fy = fields.Char(string="FY")
    fy_plus_1 = fields.Char(string="FY+1")
    fy_plus_2 = fields.Char(string="FY+2")

    fy_minus_2_label = fields.Char(
        string="FY-2 Label",
        compute="_compute_fiscal_year_labels"
    )
    fy_minus_1_label = fields.Char(
        string="FY-1 Label",
        compute="_compute_fiscal_year_labels"
    )
    fy_label = fields.Char(
        string="FY Label",
        compute="_compute_fiscal_year_labels"
    )
    fy_plus_1_label = fields.Char(
        string="FY+1 Label",
        compute="_compute_fiscal_year_labels"
    )
    fy_plus_2_label = fields.Char(
        string="FY+2 Label",
        compute="_compute_fiscal_year_labels"
    )

    @api.depends('planning_id.fiscal_year_id')
    def _compute_fiscal_year_labels(self):

        for rec in self:
            rec.fy_minus_2_label = ''
            rec.fy_minus_1_label = ''
            rec.fy_label = ''
            rec.fy_plus_1_label = ''
            rec.fy_plus_2_label = ''

            fiscal_year = rec.planning_id.fiscal_year_id
            if fiscal_year and fiscal_year.date_from and fiscal_year.date_to:
                year = fiscal_year.date_from.year

                def format_fy(offset):
                    return f"{year + offset}"

                rec.fy_minus_2_label = format_fy(-2)
                rec.fy_minus_1_label = format_fy(-1)
                rec.fy_label = format_fy(0)
                rec.fy_plus_1_label = format_fy(1)
                rec.fy_plus_2_label = format_fy(2)
