from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    rental_contract_creation = fields.Selection(
        [('auto', 'Automatic on confirmation'),
         ('manual', 'Manual (create/map from the rental order)')],
        string='Rental Contract Creation', default='auto',
        config_parameter='tbip_asset_monetisation_sale.rental_contract_creation',
        help="Control how rental contracts are created for asset rentals.",
    )
    lease_contract_creation = fields.Selection(
        [('auto', 'Automatic on confirmation'),
         ('manual', 'Manual (create/map from the lease order)')],
        string='Lease Contract Creation', default='auto',
        config_parameter='tbip_asset_monetisation_sale.lease_contract_creation',
        help="Control how lease contracts are created for asset leases.",
    )

    asset_reminder_days_before = fields.Integer(
        string='Payment Reminder (days before due date)', default=3,
        config_parameter='tbip_asset_monetisation_sale.reminder_days_before',
        help="How many days before an invoice's due date the salesperson is "
             "emailed if the asset sale invoice is still unpaid. 0 sends the "
             "reminder on the due date itself. Overdue invoices are reminded "
             "once as well.",
    )
