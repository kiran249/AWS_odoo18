from odoo import models, fields,api,_

class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    tier_type_id = fields.Many2one(
        'tier.type',
        string="Expense Tier Type"
    )
    revenue_tier_type_id = fields.Many2one(
        'tier.type',
        string="Revenue Tier Type",
    )

    show_tier_type = fields.Boolean(
        compute="_compute_show_tier_type",
        store=False
    )
    sector_id = fields.Many2one(
        'organization.sector',
        
    )
    
    off_budget = fields.Boolean(string="Off Budget", default=False)
    allow_to_spend = fields.Boolean(string="Allow to Spend", default=False)
    allow_to_collect = fields.Boolean(string="Allow to Collect", default=False)
    own_revenue_targets = fields.Boolean(
        string="Own Revenue Targets", default=False,
        help="If set, this organization can own Strategic Revenue Targets "
             "(and be selected on revenue Tier-1 ceilings).")
    own_expenditure_ceilings = fields.Boolean(
        string="Own Expenditure Ceilings", default=False,
        help="If set, this organization can own Strategic Expenditure Ceilings "
             "(and be selected on expenditure Tier-1 ceilings).")
    # In your model (account.analytic.account)
    is_segment1 = fields.Boolean(
        compute='_compute_is_segment1',
        store=False,
    )
    include_in_technical_revenue_budget = fields.Boolean(
        string="Include in Technical Revenue Budget",
        default=False,
        help="Enable this option if the organisation should be listed "
            "in the Technical Revenue Budget."
    )

    is_targeting_central = fields.Boolean(string="Targeting Central", default=False)
    is_targeting_local = fields.Boolean(string="Targeting Local", default=False)

    @api.depends('plan_id', 'plan_id.segments')
    def _compute_is_segment1(self):
        for rec in self:
            rec.is_segment1 = rec.plan_id.segments == 'segment1' and not rec.parent_id


    @api.depends('plan_id')
    def _compute_show_tier_type(self):
        for rec in self:
            rec.show_tier_type = (
                rec.plan_id.segments == 'segment1'
                if rec.plan_id and rec.plan_id.segments
                else False
            )