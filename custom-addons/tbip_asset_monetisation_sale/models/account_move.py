import logging
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.tools import html2plaintext

_logger = logging.getLogger(__name__)

REMINDER_DAYS_PARAM = 'tbip_asset_monetisation_sale.reminder_days_before'
DEFAULT_REMINDER_DAYS = 3


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Origin flag: identifies invoices created from an asset monetisation.
    monetisation_origin = fields.Selection(
        [('sale', 'Asset Sale'), ('rental', 'Asset Rental'),
         ('lease', 'Asset Lease')],
        string='Monetisation Origin', copy=False, readonly=True,
    )
    is_monetisation_invoice = fields.Boolean(
        string='Asset Monetisation Invoice', copy=False, readonly=True,
    )
    monetisation_order_id = fields.Many2one(
        'sale.order', string='Source Monetisation Order',
        copy=False, readonly=True,
    )
    # Header custom fields carried from the order
    effective_date = fields.Date(string='Effective Date', copy=False)
    segment1 = fields.Many2one('account.analytic.account', string='Organisation')
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')

    
    payment_reminder_for = fields.Date(
        string='Reminder Sent For', copy=False, readonly=True,
        help="The due date a payment reminder was last sent for.")

    @api.model
    def _asset_reminder_days(self):
        """Days before the invoice due date to remind (Settings > Asset
        Management > Monetisation). 0 means on the due date."""
        value = self.env['ir.config_parameter'].sudo().get_param(
            REMINDER_DAYS_PARAM)
        try:
            return max(0, int(value)) if value else DEFAULT_REMINDER_DAYS
        except ValueError:
            return DEFAULT_REMINDER_DAYS

    @api.model
    def _cron_asset_sale_invoice_reminders(self):
        """Remind the salesperson about unpaid asset-sale invoices that are
        due within the configured number of days (or already overdue). One
        reminder per invoice per due date."""
        today = fields.Date.today()
        horizon = today + timedelta(days=self._asset_reminder_days())
        invoices = self.search([
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('monetisation_order_id.monetisation_type', '=', 'sale'),
            ('invoice_date_due', '!=', False),
            ('invoice_date_due', '<=', horizon),
        ]).filtered(lambda m: m.payment_reminder_for != m.invoice_date_due)
        for invoice in invoices:
            try:
                with self.env.cr.savepoint():
                    invoice._send_asset_sale_reminder(today)
            except Exception:
                _logger.exception(
                    "Payment reminder failed for invoice %s", invoice.name)

    def _notify_asset_sale_reminder_inbox(self, recipient, today):
        """Show the payment reminder in the salesperson's Odoo inbox (the
        messages icon, top right) and as a pop-up toast if they are online."""
        self.ensure_one()
        partner = recipient.partner_id
        if not partner:
            return False
        order = self.monetisation_order_id
        days_left = (self.invoice_date_due - today).days
        if days_left > 0:
            when = _("due in %s day(s)") % days_left
        elif days_left == 0:
            when = _("due today")
        else:
            when = _("overdue by %s day(s)") % -days_left
        subject = _("Payment reminder: invoice %s (asset sale %s)") % (
            self.name, order.name)
        body = Markup(
            "Invoice <b>%(inv)s</b> of asset sale <b>%(order)s</b> to "
            "<b>%(customer)s</b> is <b>%(when)s</b> (due %(due)s). "
            "Amount due: <b>%(residual)s</b>."
        ) % {
            'inv': self.name, 'order': order.name,
            'customer': self.partner_id.name, 'when': when,
            'due': self.invoice_date_due,
            'residual': self.currency_id.format(self.amount_residual),
        }
        try:
            with self.env.cr.savepoint():
                self.message_notify(
                    partner_ids=partner.ids, subject=subject, body=body,
                    author_id=self.env.ref('base.partner_root').id)
                self.env['bus.bus']._sendone(
                    partner, 'simple_notification', {
                        'title': subject, 'message': html2plaintext(body),
                        'type': 'warning', 'sticky': True})
            return True
        except Exception:
            _logger.exception("Inbox reminder failed for invoice %s", self.name)
            return False
    
    def _send_asset_sale_reminder(self, today):
        self.ensure_one()
        order = self.monetisation_order_id
        # the order's salesperson first: invoices generated from the schedule
        # default their salesperson to whoever clicked Generate Invoices
        recipient = order.user_id or self.invoice_user_id or self.create_uid
        email = recipient.email or recipient.partner_id.email
        inbox_sent = self._notify_asset_sale_reminder_inbox(recipient, today)
        if not email:
            if inbox_sent:
                self._write({'payment_reminder_for': self.invoice_date_due})
                self.invalidate_recordset(['payment_reminder_for'])
                return True
            note = _("Payment reminder not sent: %s has no email address.") \
                % recipient.name
            self.message_post(body=note)
            order.message_post(body=note)
            _logger.warning("Payment reminder for %s not sent: %s has no email",
                            self.name, recipient.name)
            return False                      # not marked, so it retries
        days_left = (self.invoice_date_due - today).days
        if days_left > 0:
            when = _("due in %s day(s)") % days_left
        elif days_left == 0:
            when = _("due today")
        else:
            when = _("overdue by %s day(s)") % -days_left
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        body = Markup(
            "<p>Dear %(user)s,</p>"
            "<p>Invoice <b>%(inv)s</b> of the asset sale <b>%(order)s</b> to "
            "<b>%(customer)s</b> is <b>%(when)s</b> (due date %(due)s) and is "
            "not fully paid.</p>"
            "<p>Invoice amount: <b>%(amount)s</b> &nbsp; Amount due: "
            "<b>%(residual)s</b></p>"
            "<p><a href='%(url)s'>Open the invoice</a></p>"
        ) % {
            'user': recipient.name, 'inv': self.name, 'order': order.name,
            'customer': self.partner_id.name, 'when': when,
            'due': self.invoice_date_due,
            'amount': self.currency_id.format(self.amount_total),
            'residual': self.currency_id.format(self.amount_residual),
            'url': "%s/web#model=account.move&id=%s&view_type=form" % (
                base, self.id),
        }
        self.env['mail.mail'].sudo().create({
            'subject': _("Payment reminder: invoice %s (asset sale %s)") % (
                self.name, order.name),
            'email_to': email,
            'body_html': body,
            'model': 'account.move',
            'res_id': self.id,
            'auto_delete': True,
        }).send()
        # low-level write: the invoice is posted, so skip the business write
        self._write({'payment_reminder_for': self.invoice_date_due})
        self.invalidate_recordset(['payment_reminder_for'])
        log = _("Payment reminder emailed to %(user)s: invoice %(inv)s is "
                "%(when)s (due date %(due)s).") % {
            'user': recipient.name, 'inv': self.name, 'when': when,
            'due': self.invoice_date_due}
        self.message_post(
            body=log, message_type='notification', subtype_xmlid='mail.mt_note')
        order.message_post(
            body=log, message_type='notification', subtype_xmlid='mail.mt_note')
        _logger.info("Payment reminder sent for invoice %s to %s",
                     self.name, email)
        return True


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    asset_id = fields.Many2one('asset.asset', string='Asset', copy=False)
