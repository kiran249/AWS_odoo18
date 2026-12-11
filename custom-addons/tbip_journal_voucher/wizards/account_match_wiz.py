from odoo import fields, models,api
from odoo.exceptions import ValidationError,UserError

class AccountMatchWiz(models.TransientModel):

    _name = 'account.match.wiz'
    _description = 'Account match wiz'
    
    partner_id = fields.Many2one('res.partner', string='Partner')
    account_id = fields.Many2one('account.account', string='Account')
    amount_currency = fields.Monetary(string='Amount in Currency')
    
    match_line_ids = fields.One2many('account.match.wiz.line', 'match_id', string='Match Lines')
    
    difference = fields.Monetary(string='Difference',compute='_compute_difference')
    currency_id = fields.Many2one('res.currency',string='Currency')
    exchange_rate = fields.Float(string='Exchange Rate' ,digits=(16, 12),default = 1)
    company_currency_id = fields.Many2one('res.currency',string='Company Currency',default=lambda self: self.env.user.company_id.currency_id.id)
    amount = fields.Monetary(string='Amount', currency_field='company_currency_id')
    
            
    def apply_action(self):
        
        move_line_list = []
        active_id = self.env.context.get('active_id')
        if active_id:
            move_line = self.env['account.move.line'].browse(active_id)
            move_line_list.append(move_line.id)
            line_list = []
            for line in self.match_line_ids:
                if line.allocation != 0:
                    vals = {'move_line_id': line.move_line_id.id,
                            'date': line.move_line_id.date,
                            'reference': line.reference,
                            'amount_currency': line.move_line_id.amount_currency,
                            'currency_id': line.move_line_id.currency_id.id,
                            'amount_residual_currency': line.move_line_id.amount_residual_currency,
                            'allocation_bool' : line.allocation_bool,
                            'allocation' : line.allocation,
                           
                            }
                    line_list.append((0, 0, vals))
                    move_line_list.append(line.move_line_id.id)
            reconcile_line_list = self.sudo().env['account.move.line'].search([('id','in',move_line_list)])
            reconcile_id = move_line.account_match_line_ids = line_list
            if move_line.parent_state == 'posted':
                reconcile_line_list.reconcile()
    
    
    def default_get(self, fields):
        res = super(AccountMatchWiz, self).default_get(fields)
        active_id = self.env.context.get('active_id')

        if active_id:
            move_line = self.env['account.move.line'].browse(active_id)
            res['account_id'] = move_line.account_id.id
            res['partner_id'] = move_line.partner_id.id
            res['amount_currency'] = move_line.amount_currency
            res['exchange_rate'] = move_line.move_id.exchange_rate
            res['amount'] = move_line.debit - move_line.credit
            res['currency_id'] = move_line.currency_id.id
            move_lines = self.env['account.move.line'].search([('parent_state', '=', 'posted'),
                                                            ('amount_residual', '!=', 0.0),
                                                           ('partner_id', '=', move_line.partner_id.id),
                                                           ('account_id', '=', move_line.account_id.id),
                                                           ('id','!=', move_line.id),
                                                           ('company_id','=',move_line.company_id.id)])
            
            line_ids = []
            if move_line.parent_state == 'posted' and move_line.account_match_line_ids:
                for move in move_line.account_match_line_ids:
                    line_ids.append((0, 0, {'match_id': self.id,
                                        'date': move.date,
                                        'amount_currency': move.amount_currency,
                                        'currency_id': move.currency_id.id,
                                        'amount_residual_currency': move.amount_residual_currency,
                                        # 'balance_lc': move.amount_residual,
                                        
                                        
                                        'reference' : move.reference,
                                        'move_line_id' : move.move_line_id.id,
                                        'allocation_bool' : move.allocation_bool,
                                        'allocation' : move.allocation
                                        }))
            else:
                    print("move_lines------------",move_lines)
                    print("move_line.account_match_line_ids------------",move_line.account_match_line_ids)
                    line_list = move_lines.ids
                    for line in move_line.account_match_line_ids:
                        if line.move_line_id.id in line_list:
                            print("line.id------------",line.id)
                            line_list.remove(line.move_line_id.id)
                            print("after------------",line_list) 
                        # for move in move_lines:
                        #     if line.move_line_id.id != move.id:
                    print("line_list-------------",line_list)
                    if line_list:
                        for move in line_list:
                            move = self.env['account.move.line'].browse(move)
                            if move.id not in move_line.account_match_line_ids.ids: 
                                line_ids.append((0, 0, {'match_id': self.id,
                                                    'date': move.date,
                                                    'date_maturity': move.date_maturity,
                                                    'amount_currency': move.amount_currency,
                                                    'currency_id': move.currency_id.id,
                                                    'amount_residual_currency': move.amount_residual_currency,
                                                    'balance_lc': move.amount_residual,
                                                    'reference' : move.move_id.name,
                                                    'move_line_id' : move.id
                                                    }))
            
            res['match_line_ids'] = line_ids

        return res
    
    @api.depends('amount_currency', 'match_line_ids.allocation')
    def _compute_difference(self):
        for rec in self:
            total_allocation = sum(rec.match_line_ids.mapped('allocation_bc'))
            rec.difference = rec.amount + total_allocation
            # if rec.amount + total_allocation > 0:
            #     raise UserError("Allocation Amount can not be higher than the Payment")
    
    
    
class AccountMatchWizLine(models.TransientModel):
    _name = 'account.match.wiz.line'
    _description = 'match wizard line'    

    match_id = fields.Many2one('account.match.wiz', string='Match')
    
    move_line_id = fields.Many2one('account.move.line', string='Move Line')
    date = fields.Date(string='Date')
    date_maturity = fields.Date(string='Due Date')
    reference = fields.Char(string='Reference')
    amount_currency = fields.Monetary(string='Amount')
    currency_id = fields.Many2one('res.currency',string='Currency')
    amount_residual_currency = fields.Monetary(string='Balance(FC)')
    balance_lc = fields.Monetary(string='Balance',currency_field='company_currency_id')
    
    allocation_bool = fields.Boolean()
    allocation = fields.Monetary(string='Allocation(FC)')
    allocation_bc = fields.Monetary(string='Allocation',compute='compute_allocation',currency_field='company_currency_id')
    company_currency_id = fields.Many2one('res.currency',string='Company Currency',default=lambda self: self.env.user.company_id.currency_id.id)
    
    
    @api.onchange('allocation_bool')
    def onchange_allocation_bool(self):
        for rec in self:
            if rec.allocation_bool:
                rec.allocation = rec.amount_residual_currency
            else:
                rec.allocation = 0
    
    # @api.onchange('allocation')
    # def onchange_allocation(self):
    #     print("self.match_id.difference =======================",self.match_id.difference )
    #     if self.match_id.difference > 0:
    #         raise UserError("Allocation Amount can not be higher than the Payment")
    
    
    # @api.depends('allocation')
    # def compute_allocation(self):
    #     for rec in self:
    #         rec.allocation_bc = rec.allocation * rec.match_id.exchange_rate
    @api.depends('allocation')
    def compute_allocation(self):
        for rec in self:
            print("1111111111111")
            if rec.allocation != 0:
                allocation_bc = rec.allocation * rec.match_id.exchange_rate
                print("allocation_bc------rec.balance_lc",allocation_bc,rec.balance_lc)
                if allocation_bc - rec.balance_lc < 0.1:
                    rec.allocation_bc = rec.balance_lc
                else:
                    rec.allocation_bc = allocation_bc
            else:
                rec.allocation_bc = 0
    
    
            
    # @api.depends('amount_residual_currency')
    # def compute_balance_lc(self):
    #     for rec in self:
    #         rec.balance_lc = rec.amount_residual
