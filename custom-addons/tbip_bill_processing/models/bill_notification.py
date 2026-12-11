from odoo import models, fields


class BillNotification(models.Model):
    _name = 'bill.notification'
    _description = 'Bill Approval Notification'
    _order = 'date desc'

    move_id = fields.Many2one(
        'account.move', string='Bill',
        required=True, ondelete='cascade', index=True)
    sub_status_id = fields.Many2one('sub.status', string='Sub Status')
    partner_ids = fields.Many2many('res.partner', string='Recipients')
    date = fields.Datetime(string='Sent On', default=fields.Datetime.now)
    body = fields.Html(string='Message')
    active = fields.Boolean(default=True)