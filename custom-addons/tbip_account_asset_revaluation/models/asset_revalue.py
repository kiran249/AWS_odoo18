from odoo import models, fields, api, _
from odoo.exceptions import UserError


class AssetRevalue(models.Model):
    _name = 'asset.revalue'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _description = 'Asset Revaluation'
    _order = 'id desc'
    _rec_name = 'name'

    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True,
        default=lambda self: _('New'), tracking=True,
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        default='draft', required=True, index=True, copy=False, tracking=True,
    )
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company, required=True,
    )
    currency_id = fields.Many2one(
        related='company_id.currency_id', readonly=True,
    )

    asset_id = fields.Many2one(
        'asset.asset', string='Asset', required=True, tracking=True,
        domain="[('state', 'in', ('running', 'paused', 'fully_depreciated'))]",
    )
    revalue_date = fields.Date(
        string='Revalue Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    direction = fields.Selection(
        [('uplift', 'Revaluation'), ('impairment', 'Devaluation')],
        string='Valuation Type', required=True, default='uplift',
        tracking=True,
    )
    amount = fields.Monetary(required=True, tracking=True)

    # Accounts (memorandum in cash-basis; used only when posting journals)
    counterpart_account_id = fields.Many2one(
        'account.account', string='Counterpart Account',
    )
    revaluation_reserve_account_id = fields.Many2one(
        'account.account', string='Revaluation Reserve Account',
    )
    revaluation_income_account_id = fields.Many2one(
        'account.account', string='Revaluation Income Account',
    )

    nbv = fields.Monetary(string='NBV', compute='_compute_nbv', readonly=True)
    new_nbv = fields.Monetary(
        string='New NBV', compute='_compute_new_nbv', readonly=True,
    )
    notes = fields.Text()
    revised_useful_life = fields.Integer(
        string='Revised Useful Life (Years)', tracking=True,
        help='Remaining useful life in years after the revaluation.',
    )
    physical_condition = fields.Selection(
        [('good', 'Good'), ('fair', 'Fair'), ('poor', 'Poor')],
        string='Physical Condition', tracking=True,
    )
    valuation_basis = fields.Selection(
        [
            ('market_value', 'Market Value'),
            ('replacement_cost', 'Replacement Cost'),
            ('depreciated_replacement_cost', 'Depreciated Replacement Cost'),
        ],
        string='Basis of Valuation', tracking=True,
    )

    @api.onchange('asset_id')
    def _onchange_asset_pull_accounts(self):
        """Auto-fill revaluation accounts from the asset's category.
        Values remain editable after being pulled."""
        category = self.asset_id.category_id
        if category:
            self.counterpart_account_id = \
                category.revaluation_counterpart_account_id
            self.revaluation_reserve_account_id = \
                category.revaluation_reserve_account_id
            self.revaluation_income_account_id = \
                category.revaluation_income_account_id

    @api.depends('asset_id', 'asset_id.net_book_value')
    def _compute_nbv(self):
        for rec in self:
            rec.nbv = rec.asset_id.net_book_value if rec.asset_id else 0.0

    @api.depends('nbv', 'amount', 'direction')
    def _compute_new_nbv(self):
        for rec in self:
            sign = 1 if rec.direction == 'uplift' else -1
            rec.new_nbv = rec.nbv + sign * (rec.amount or 0.0)

    def _check_amount_positive(self, amount):
        if (amount or 0.0) <= 0:
            raise UserError(_(
                "The revaluation amount must be greater than zero. "
                "Use the Valuation Type to choose Revaluation or Devaluation."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_amount_positive(vals.get('amount'))
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'asset.revalue'
                ) or _('New')
        return super().create(vals_list)

    def write(self, vals):
        if 'amount' in vals:
            self._check_amount_positive(vals['amount'])
        return super().write(vals)

    _REVALUATION_MANDATORY_FIELDS = (
        'amount', 'revised_useful_life', 'physical_condition',
        'valuation_basis',
    )

    def _check_revaluation_mandatory_fields(self):
        """Mandatory Field Check (FIN.P07.5): block submission while any
        mandatory revaluation field is empty."""
        for rec in self:
            missing = [
                rec._fields[fname].string
                for fname in self._REVALUATION_MANDATORY_FIELDS
                if not rec[fname] or (
                    fname in ('amount', 'revised_useful_life')
                    and rec[fname] <= 0)
            ]
            if missing:
                raise UserError(_(
                    "Fill in the mandatory fields before submitting "
                    "%(ref)s:\n- %(fields)s",
                    ref=rec.name, fields="\n- ".join(missing),
                ))
    
    def action_approve(self):
        for rec in self:
            if rec.state == 'approved':
                continue
            rec._apply_to_asset()
            rec.sudo().write({'state': 'approved'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ('approved', 'pending_approval'):
                raise UserError(_(
                    "Only records in 'Approved' or 'Pending Approval' "
                    "state can be reset to draft."
                ))
            rec.sudo().write({'state': 'draft'})
        return True

    def _apply_to_asset(self):
        """Reuse the asset engine's revaluation core."""
        self.ensure_one()
        if not self.asset_id:
            raise UserError(_("Select an asset to revalue."))
        self._check_revaluation_mandatory_fields()
        self.asset_id._apply_revaluation(
            direction=self.direction,
            amount=self.amount,
            revalue_date=self.revalue_date,
            counterpart_account=self.counterpart_account_id or None,
            revaluation_reserve_account=(
                self.revaluation_reserve_account_id or None),
            revaluation_income_account=(
                self.revaluation_income_account_id or None),
            notes=self.notes,
        )
        return True
