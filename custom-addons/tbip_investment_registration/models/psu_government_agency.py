from odoo import api, fields, models, _


class PsuGovernmentAgency(models.Model):
    _name = 'psu.government.agency'
    _description = 'PSU / Government Agency'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Agency ID',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        tracking=True,
    )

    partner_id = fields.Many2one(
        'res.partner',
        string='Agency',
        
        domain="[('is_company', '=', True), ('is_psu_agency', '=', True)]",
        ondelete='restrict',
        tracking=True,
    )

    # Contact Information
    email = fields.Char(
        string='Email',
        related='partner_id.email',
        readonly=True,
    )

    phone = fields.Char(
        string='Phone',
        related='partner_id.phone',
        readonly=True,
    )

    mobile = fields.Char(
        string='Mobile',
        related='partner_id.mobile',
        readonly=True,
    )

    website = fields.Char(
        string='Website',
        related='partner_id.website',
        readonly=True,
    )

    # Address Information
    street = fields.Char(
        string='Street',
        related='partner_id.street',
        readonly=True,
    )

    street2 = fields.Char(
        string='Street 2',
        related='partner_id.street2',
        readonly=True,
    )

    city = fields.Char(
        string='City',
        related='partner_id.city',
        readonly=True,
    )

    state_id = fields.Many2one(
        'res.country.state',
        string='State',
        related='partner_id.state_id',
        readonly=True,
    )

    zip = fields.Char(
        string='ZIP',
        related='partner_id.zip',
        readonly=True,
    )

    country_id = fields.Many2one(
        'res.country',
        string='Country',
        related='partner_id.country_id',
        readonly=True,
    )

    # Bank Details
    bank_ids = fields.One2many(
        'res.partner.bank',
        related='partner_id.bank_ids',
        string='Bank Accounts',
        readonly=True,
    )

    active = fields.Boolean(
        string='Active',
        default=True,
    )

    display_name = fields.Char(
        compute='_compute_display_name',
        recursive=True,
    )

    @api.depends('name', 'partner_id.name')
    def _compute_display_name(self):
        for record in self:
            if record.partner_id:
                record.display_name = (
                    f"{record.name} - {record.partner_id.name}"
                )
            else:
                record.display_name = record.name
                
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'psu.government.agency'
                ) or _('New')
        return super().create(vals_list)

    