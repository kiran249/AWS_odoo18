from odoo import api, fields, models, _


class AccountFiscalClosingPreview(models.Model):
    _name = 'account.fiscal.closing.preview'
    _description = 'Fiscal Year Closing Entry Preview'
    _order = 'is_result_line, sequence, id'

    fiscalyear_id = fields.Many2one('account.fiscal.year', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='fiscalyear_id.company_id', store=True)
    currency_id = fields.Many2one(related='fiscalyear_id.currency_id')
    sequence = fields.Integer()
    account_id = fields.Many2one('account.account', string='Account', required=True)
    account_type = fields.Selection(related='account_id.account_type', string='Type')
    partner_id = fields.Many2one('res.partner', string='Partner')
    analytic_distribution = fields.Json()
    analytic_label = fields.Char('Analytic', compute='_compute_analytic_label')
    is_result_line = fields.Boolean('Retained Earnings Line')
    balance = fields.Monetary('Balance of the Year', currency_field='currency_id')
    closing_debit = fields.Monetary(currency_field='currency_id')
    closing_credit = fields.Monetary(currency_field='currency_id')

    @api.depends('analytic_distribution')
    def _compute_analytic_label(self):
        Analytic = self.env['account.analytic.account']
        for line in self:
            if not line.analytic_distribution:
                line.analytic_label = _('Result to retained earnings') if line.is_result_line else False
                continue
            parts = []
            for key, pct in line.analytic_distribution.items():
                names = Analytic.browse([int(i) for i in str(key).split(',')]).exists().mapped('name')
                parts.append('%s %s%%' % (' / '.join(names), round(pct, 2)))
            line.analytic_label = ', '.join(parts)
