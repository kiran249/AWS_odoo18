from odoo import models, fields, api, _
from odoo.exceptions import UserError


class AssetDispose(models.Model):
    _name = 'asset.dispose'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _description = 'Asset Disposal'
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
    disposal_date = fields.Date(
        string='Disposal Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    proceeds = fields.Monetary(default=0.0, tracking=True)
    partner_id = fields.Many2one(
        'res.partner', string='Buyer / Counterparty', tracking=True,
    )

    # Accounts (memorandum in cash-basis; used only when posting journals)
    cash_account_id = fields.Many2one(
        'account.account', string='Proceeds Account',
    )
    revaluation_reserve_account_id = fields.Many2one(
        'account.account', string='Revaluation Reserve Account',
    )
    retained_earnings_account_id = fields.Many2one(
        'account.account', string='Retained Earnings Account',
    )

    nbv = fields.Monetary(string='NBV', compute='_compute_nbv', readonly=True)
    expected_gain_loss = fields.Monetary(
        string='Expected Gain / Loss', compute='_compute_gain_loss',
        readonly=True,
    )
    notes = fields.Text()

    @api.depends('asset_id', 'asset_id.net_book_value')
    def _compute_nbv(self):
        for rec in self:
            rec.nbv = rec.asset_id.net_book_value if rec.asset_id else 0.0

    @api.depends('nbv', 'proceeds')
    def _compute_gain_loss(self):
        for rec in self:
            rec.expected_gain_loss = (rec.proceeds or 0.0) - rec.nbv

    @api.onchange('asset_id')
    def _onchange_asset_pull_accounts(self):
        """Auto-fill disposal accounts from the asset's category.
        Values remain editable after being pulled."""
        category = self.asset_id.category_id
        if category:
            self.revaluation_reserve_account_id = \
                category.revaluation_reserve_account_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'asset.dispose'
                ) or _('New')
        return super().create(vals_list)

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
        """Reuse the asset engine's disposal core."""
        self.ensure_one()
        if not self.asset_id:
            raise UserError(_("Select an asset to dispose."))
        self.asset_id._apply_disposal(
            disposal_date=self.disposal_date,
            proceeds=self.proceeds,
            partner=self.partner_id or None,
            cash_account=self.cash_account_id or None,
            revaluation_reserve_account=(
                self.revaluation_reserve_account_id or None),
            retained_earnings_account=(
                self.retained_earnings_account_id or None),
            notes=self.notes,
        )
        return True
