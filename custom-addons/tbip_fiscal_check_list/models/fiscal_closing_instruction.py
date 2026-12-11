from odoo import api, fields, models, _, Command
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

from odoo.addons.tbip_fiscal_year.models.account_fiscal_year import _check_fiscal_manager


class FiscalClosingInstruction(models.Model):
    """Step 1 of the year-end procedure: the Ministry sends the closing instruction with the
    cut-off dates to the Ordonators and Heads of Finance. Opened from the first row of
    "Fiscal Year Checks"; sending it completes that row. Kept as a record of what was sent."""
    _name = 'fiscal.closing.instruction'
    _description = 'Closing Instruction'
    _rec_name = 'subject'
    _order = 'sent_date desc, id desc'

    fiscalyear_id = fields.Many2one('account.fiscal.year', required=True, ondelete='restrict',
        readonly=True, index=True)
    subject = fields.Char(required=True)
    body = fields.Html('Instruction', sanitize=True)
    state = fields.Selection([('draft', 'Draft'), ('sent', 'Sent')], default='draft',
        required=True, readonly=True, copy=False)
    sent_date = fields.Datetime(readonly=True, copy=False)
    sent_by_id = fields.Many2one('res.users', string='Sent By', readonly=True, copy=False)
    message_id = fields.Many2one('mail.message', string='Chatter Message', readonly=True,
        copy=False, ondelete='set null')
    organization_ids = fields.Many2many('account.analytic.account', 'fiscal_instruction_org_rel',
        'instruction_id', 'organization_id', string='Organizations',
        help='Send to the users of these organizations (their allowed organizations). Sub-organizations '
             'are not added. Leave empty to send to everybody who receives closing instructions.')
    allowed_organization_ids = fields.Many2many('account.analytic.account',
        compute='_compute_allowed_organization_ids')
    recipient_ids = fields.Many2many('res.users', 'fiscal_instruction_user_rel', 'instruction_id', 'user_id',
        string='Send To', compute='_compute_recipient_ids', store=True, readonly=False,
        domain="[('share', '=', False)]",
        help='Users of the group "Receive Closing Instructions", for the selected organizations. '
             'You can add or remove users.')

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        year = self.env['account.fiscal.year'].browse(
            vals.get('fiscalyear_id') or self.env.context.get('default_fiscalyear_id'))
        if year:
            vals.setdefault('subject', _('Closing instruction - %s', year.display_name))
            # vals.setdefault('body', self._default_body(year))
        if 'recipient_ids' in fields_list:
            group = self.env.ref(
                'tbip_fiscal_year.group_fiscal_closing_instruction',
                raise_if_not_found=False
            )
            if group:
                users = group.sudo().users.filtered(
                    lambda u: u.active and not u.share
                )
                vals['recipient_ids'] = [(6, 0, users.ids)]
        return vals

    # _default_body: keep your commented block here unchanged

    @api.depends('fiscalyear_id')
    @api.depends_context('uid')
    def _compute_allowed_organization_ids(self):
        allowed = self.env['account.fiscal.check.result']._allowed_organizations()
        for rec in self:
            rec.allowed_organization_ids = allowed

    @api.depends('state')
    def _compute_recipient_ids(self):
        group = self.env.ref(
            'tbip_fiscal_year.group_fiscal_closing_instruction',
            raise_if_not_found=False
        )

        members = group.sudo().users.filtered(
            lambda u: u.active and not u.share
        ) if group else self.env['res.users']

        for rec in self:
            if rec.state == 'sent':
                continue

            rec.recipient_ids = members

    def write(self, vals):
        if any(rec.state == 'sent' for rec in self) and set(vals) - {'message_id'}:
            raise UserError(_('A sent closing instruction cannot be modified.'))
        return super().write(vals)

    def unlink(self):
        if any(rec.state == 'sent' for rec in self):
            raise UserError(_('A sent closing instruction cannot be deleted.'))
        return super().unlink()

    def action_send(self):
        """Email + Discuss inbox notification to each recipient, a copy and a log note in the
        chatter of the fiscal year (same way as "Notify Ordinators" of the Budget Instructions)."""
        self.ensure_one()
        _check_fiscal_manager(self.env)
        if self.state == 'sent':
            raise UserError(_('This instruction has already been sent.'))
        if not self.recipient_ids:
            raise UserError(_('Select at least one user to send the instruction to.'))
        if not html2plaintext(self.body or '').strip():
            raise UserError(_('The instruction is empty.'))
        year = self.fiscalyear_id.sudo()
        users = self.recipient_ids
        partners = users.partner_id
        message = year.message_post(
            subject=self.subject, body=self.body, message_type='comment', subtype_xmlid='mail.mt_comment')
        missing = partners - message.notification_ids.res_partner_id
        with_email = missing.filtered('email')
        self.env['mail.mail'].sudo().create([{
            'mail_message_id': message.id,
            'subject': self.subject,
            'body_html': self.body,
            'recipient_ids': [Command.link(partner.id)],
            'auto_delete': False,
        } for partner in with_email])
        if missing:
            self.env['mail.notification'].sudo().create([{
                'mail_message_id': message.id,
                'res_partner_id': partner.id,
                'notification_type': 'inbox',
                'notification_status': 'ready',
            } for partner in missing])
        log = _('Closing instruction sent to: %s.', ', '.join(users.mapped('name')))
        no_email = partners.filtered(lambda p: not p.email)
        if no_email:
            log += ' ' + _('No email address (inbox only): %s.', ', '.join(no_email.mapped('name')))
        year.message_post(body=log, message_type='notification', subtype_xmlid='mail.mt_note')
        details = _('Sent to %(count)s user(s)', count=len(users))
        if self.organization_ids:
            details += _('. Organizations: %s', ', '.join(self.organization_ids.mapped('display_name')))
        year._log_audit('instruction_sent', reason=self.subject, details=details)

        # record the send (state first, so write() lock applies afterwards)
        super(FiscalClosingInstruction, self).write({
            'state': 'sent',
            'sent_date': fields.Datetime.now(),
            'sent_by_id': self.env.user.id,
            'message_id': message.id,
        })
        year._refresh_instruction_check()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Closing Instruction Sent'),
                'message': _('Notified %s user(s).', len(users)),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
