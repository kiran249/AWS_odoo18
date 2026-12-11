from odoo import api, fields, models, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


class AccountFiscalYear(models.Model):
    _name = 'account.fiscal.year'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Fiscal Year'

    name = fields.Char(string='Name', required=True)
    date_from = fields.Date(string='Start Date', required=True,
        help='Start Date, included in the fiscal year.')
    date_to = fields.Date(string='End Date', required=True,
        help='Ending Date, included in the fiscal year.')
    company_id = fields.Many2one('res.company', string='Company', required=True,
        default=lambda self: self.env.company)
    
    
    code = fields.Char('Code',required=True, tracking=True,default='/')
    period_ids = fields.One2many('account.fiscal.period', 'fiscalyear_id', 'Periods', tracking=True)
    state = fields.Selection(
        [('draft', 'Draft'),
         ('open', 'Open'),('done', 'Closed')],
        'Status', readonly=True, default='draft', tracking=True)
    comments = fields.Text('Comments')



    @api.constrains('date_from', 'date_to', 'company_id')
    def _check_dates(self):
        '''
        Check interleaving between fiscal years.
        There are 3 cases to consider:

        s1   s2   e1   e2
        (    [----)----]

        s2   s1   e2   e1
        [----(----]    )

        s1   s2   e2   e1
        (    [----]    )
        '''
        for fy in self:
            # Starting date must be prior to the ending date
            date_from = fy.date_from
            date_to = fy.date_to
            if date_to < date_from:
                raise ValidationError(_('The ending date must not be prior to the starting date.'))
            domain = [
                ('id', '!=', fy.id),
                ('company_id', '=', fy.company_id.id),
                '|', '|',
                '&', ('date_from', '<=', fy.date_from), ('date_to', '>=', fy.date_from),
                '&', ('date_from', '<=', fy.date_to), ('date_to', '>=', fy.date_to),
                '&', ('date_from', '<=', fy.date_from), ('date_to', '>=', fy.date_to),
            ]
            if self.search_count(domain) > 0:
                raise ValidationError(_('You can not have an overlap between two fiscal years, '
                                        'please correct the start and/or end dates of your fiscal years.'))
                
                
                   
    @api.onchange('name')
    def _onchange_fiscal_year_id(self):
        if self.name:
            self.code = 'FY/'+str(self.name)


    def open(self):
        for rec in self:
            rec.write({'state':'open'})
            rec.period_ids.write({'state': 'open'})


    def set_to_draft(self):
        for rec in self:
            rec.write({'state':'draft'})
            rec.period_ids.write({'state':'draft'})
            
    def done(self):
        for rec in self:
            rec.period_ids.write({'special':False})
            rec.write({'state':'done'}) 
            rec.period_ids.write({'state':'done'})        

     

    '''@api.multi
    @api.constrains('date_from','date_to')
    def _check_period(self):
        for rec in self:
            if rec.date_from and rec.date_to:
                if rec.date_from > rec.date_to:
                    raise ValidationError(_('The start date must be before end date.'))
                fiscal_rec_start = self.search([('date_from','<=',rec.date_from),('date_to','>=',rec.date_from),('id','!=',rec.id)])
                if fiscal_rec_start:
                    raise ValidationError(_('The start date is within other fiscal year period.'))
                fiscal_rec_end = self.search([('date_from','<=',rec.date_to),('date_to','>=',rec.date_to),('id','!=',rec.id)])
                if fiscal_rec_end:
                    raise ValidationError(_('The end date is within other fiscal year period.'))'''
    # _sql_constraints = [
    #     ('fiscalyear_per_company_uniq', 'unique(fiscal_year_id,company_id)', _('The Fiscal Year must be unique For Periods!'))
    # ]            
    _sql_constraints = [
        (
            'fiscalyear_per_company_uniq',
            'unique(fiscal_year_id,company_id)',
            'The Fiscal Year must be unique For Periods!'
        )
    ]

    @api.constrains('date_from', 'date_to', 'company_id')
    def _check_dates(self):
        for fy in self:
            # Starting date must be prior to the ending date
            date_from = fy.date_from
            date_to = fy.date_to
            if date_to < date_from:
                raise ValidationError(_('The ending date must not be prior to the starting date.'))


            domain = [
                ('id', '!=', fy.id),
                ('company_id', '=', fy.company_id.id),
                '|', '|',
                '&', ('date_from', '<=', fy.date_from), ('date_to', '>=', fy.date_from),
                '&', ('date_from', '<=', fy.date_to), ('date_to', '>=', fy.date_to),
                '&', ('date_from', '<=', fy.date_from), ('date_to', '>=', fy.date_to),
            ]


            if self.search_count(domain) > 0:
                raise ValidationError(_('You can not have an overlap between two fiscal years, please correct the start and/or end dates of your fiscal years.'))



    def create_period(self, interval=1):
        for fy in self:
            fy.period_ids.unlink()  # Remove existing periods

            ds = fy.date_from
            date_to = fy.date_to
            index = 1

            while ds <= date_to:
                de = ds + relativedelta(months=interval, days=-1)
                if de > date_to:
                    de = date_to

                self.env['account.fiscal.period'].create({
                    'sequence': index,
                    'code': '%02d/%s' % (index, ds.strftime('%Y')),
                    'date_from': ds,
                    'date_to': de,
                    'fiscalyear_id': fy.id,
                })

                ds = ds + relativedelta(months=interval)
                index += 1

    def create_periods(self):
        """Create monthly periods"""
        self.create_period(interval=1)

    def create_period3(self):
        """Create quarterly periods"""
        self.create_period(interval=3)
        
        


class AccountFiscalPeriod(models.Model):
    _name = "account.fiscal.period"
    _description = "Account Fiscal period"
    _inherit = ['mail.thread']
    _order = "date_from asc"
    _rec_name = "code"

    sequence = fields.Integer('Sequence', default=1)
    code = fields.Char('Code', tracking=True)
    special = fields.Boolean('Opening/Closing', tracking=True)
    date_from = fields.Date('From', required=True, tracking=True)
    date_to = fields.Date('To', required=True, tracking=True)
    fiscalyear_id = fields.Many2one('account.fiscal.year', 'Fiscal Year', tracking=True)
    company_id = fields.Many2one('res.company',string='Company',related='fiscalyear_id.company_id',store=True)
    state = fields.Selection(
        [('draft', 'Draft'),
         ('open', 'Open'),('done', 'Closed')],
        'Status', default='draft', tracking=True)

    def get_closest_open_date(self,dates):
        period = self.sudo().with_context(company_id=self.env.company.id).search([('date_from', '<=', dates), ('date_to', '>=', dates),('special','=',True),('company_id','=',self.env.company.id)],limit=1)
        if period:
            return dates
        else:
            period = self.sudo().with_context(company_id=self.env.company.id).search([('date_from', '>=', dates),('special','=',True),('company_id','=',self.env.company.id)],limit=1)
            if period:
                return period.date_from
            else:
                return dates
                
                
    def action_close_period(self):
        for rec in self:
            if rec.state != 'done':
                rec.state = 'done'

    def action_open_period(self):
        for rec in self:
            if rec.state != 'open':
                rec.state = 'open'


    def get_closest_open_by_period(self,dates):
        period = self.sudo().with_context(company_id=self.env.company.id).search([('date_from', '<=', dates), ('date_to', '>=', dates),('special','=',True),('company_id','=',self.env.company.id)],limit=1)
        if period:
            return {'date_from':period['date_from'],'date_to':period['date_to']}
        else:
            period = self.sudo().with_context(company_id=self.env.company.id).search([('special','=',True),('company_id','=',self.env.company.id)],order='date_from desc',limit=1)
            if period:
                return {'date_from':period['date_from'],'date_to':period['date_to']}    
            else:          
                return False
        
        
    
    
