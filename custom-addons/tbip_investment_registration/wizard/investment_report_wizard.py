from odoo import fields, models, _
from odoo.exceptions import UserError


class InvestmentReportWizard(models.TransientModel):
    _name = 'investment.report.wizard'
    _description = 'Investment Report Wizard'

    # ---------------------------------------------------------
    # Report Filters
    # ---------------------------------------------------------

    date_from = fields.Date(
        string='Investment Date From',
    )

    date_to = fields.Date(
        string='Investment Date To',
    )

    psu_agency_id = fields.Many2one(
        'psu.government.agency',
        string='PSU / Government Agency',
    )

    investment_type = fields.Selection(
        [
            ('long_term', 'Long-Term Investment'),
            ('current_savings_account', 'Current Savings Account'),
            ('government_bcl_bonds', 'Government / BCL Bonds'),
            ('short_term_market', 'Short-Term Market Investment'),
        ],
        string='Investment Type',
    )

    investment_status = fields.Selection(
        [
            ('active', 'Active'),
            ('closed', 'Closed'),
        ],
        string='Investment Status',
    )

    investment_state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string='Validation State',
    )

    # ---------------------------------------------------------
    # Wizard State
    # ---------------------------------------------------------

    state = fields.Selection(
        [
            ('filters', 'Filters'),
            ('preview', 'Preview'),
        ],
        string='Wizard State',
        default='filters',
        required=True,
    )

    # ---------------------------------------------------------
    # Report Data
    # ---------------------------------------------------------

    investment_ids = fields.Many2many(
        'investment.registration',
        string='Investments',
    )

    preview_html = fields.Html(
        string='Report Preview',
        sanitize=False,
    )

    # ---------------------------------------------------------
    # Get Investments
    # ---------------------------------------------------------

    def _get_investments(self):
        self.ensure_one()

        domain = []

        if self.date_from:
            domain.append(
                ('investment_date', '>=', self.date_from)
            )

        if self.date_to:
            domain.append(
                ('investment_date', '<=', self.date_to)
            )

        if self.psu_agency_id:
            domain.append(
                ('psu_agency_id', '=', self.psu_agency_id.id)
            )

        if self.investment_type:
            domain.append(
                ('investment_type', '=', self.investment_type)
            )

        if self.investment_status:
            domain.append(
                ('investment_status', '=', self.investment_status)
            )

        if self.investment_state:
            domain.append(
                ('state', '=', self.investment_state)
            )

        return self.env['investment.registration'].search(
            domain,
            order='investment_date desc, id desc',
        )

    
    def _get_currency_totals(self, investments):
        totals = {}

        for investment in investments:
            currency = investment.currency_id

            if currency.id not in totals:
                totals[currency.id] = {
                    'currency': currency,
                    'amount': 0.0,
                    'expected_return': 0.0,
                }

            totals[currency.id]['amount'] += investment.amount
            totals[currency.id]['expected_return'] += investment.expected_return

        return list(totals.values())


    def action_preview(self):
        self.ensure_one()

        investments = self._get_investments()

        self.investment_ids = [(6, 0, investments.ids)]

        self.preview_html = self.env['ir.qweb']._render(
            'tbip_investment_registration.investment_report_preview',
            {
                'wizard': self,
                'investments': investments,
                'currency_totals': self._get_currency_totals(investments),
                'report_date': fields.Date.context_today(self),
                'date_from': self.date_from,
                'date_to': self.date_to,
            },
        )

        self.state = 'preview'

        return {
            'type': 'ir.actions.act_window',
            'name': _('Investment Report'),
            'res_model': 'investment.report.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }

    # ---------------------------------------------------------
    # Back to Filters
    # ---------------------------------------------------------

    def action_back(self):
        self.ensure_one()

        self.state = 'filters'

        return {
            'type': 'ir.actions.act_window',
            'name': _('Investment Report'),
            'res_model': 'investment.report.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }

    # ---------------------------------------------------------
    # Print PDF
    # ---------------------------------------------------------

    def action_print_pdf(self):
        self.ensure_one()

        investments = self._get_investments()

        if not investments:
            raise UserError(
                _('No investments found for the selected filters.')
            )

        return self.env.ref(
            'tbip_investment_registration.action_investment_report_pdf'
        ).report_action(
            self,
            data={
                'investment_ids': investments.ids,
                'date_from': self.date_from,
                'date_to': self.date_to,
                'report_date': fields.Date.context_today(self),
            },
        )