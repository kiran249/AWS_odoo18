from odoo import fields, models, _
from odoo.exceptions import AccessError, UserError

APPROVAL_SUMMARY = 'Fiscal closing approval'


class FiscalClosingMixin(models.AbstractModel):
    """Shared approval (four-eyes) and audit log helpers for
    fiscal years and fiscal periods."""
    _name = 'fiscal.closing.mixin'
    _description = 'Fiscal Closing Approval & Audit Mixin'

    approval_state = fields.Selection([
        ('none', 'Not Requested'),
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], string='Approval', default='none', copy=False, readonly=True)
    approval_action = fields.Selection(
        [('close', 'Close'), ('reopen', 'Reopen')],
        string='Requested Action', copy=False, readonly=True)
    approval_requested_by = fields.Many2one('res.users', string='Requested By', copy=False, readonly=True)
    approval_reason = fields.Text(string='Request Reason', copy=False, readonly=True)
    approval_payload = fields.Json(copy=False, readonly=True)
    can_approve = fields.Boolean(compute='_compute_can_approve')

    def _compute_can_approve(self):
        # Fiscal Year Managers approve; four-eyes rule: never their own request.
        is_manager = self.env.user.has_group('tbip_fiscal_year.group_fiscal_year')
        for rec in self:
            rec.can_approve = (is_manager and rec.approval_state == 'pending'
                               and rec.approval_requested_by != self.env.user)

    # ------------------------------------------------------------------
    # Hooks implemented by the concrete models
    # ------------------------------------------------------------------
    def _approval_required(self):
        return False

    def _audit_values(self):
        return {}

    def _execute_approved_action(self, action, payload, reason):
        raise NotImplementedError()

    # ------------------------------------------------------------------
    # Approval workflow
    # ------------------------------------------------------------------
    def _needs_approval(self):
        self.ensure_one()
        return bool(self._approval_required()) and not self.env.context.get('fiscal_approved')

    def _get_approver_users(self):
        group = self.env.ref('tbip_fiscal_year.group_fiscal_year', raise_if_not_found=False)
        if not group:
            return self.env['res.users']
        users = group.user_ids if 'user_ids' in group._fields else group.users
        company = self.company_id
        return users.filtered(lambda u: not u.share and (not company or company in u.company_ids))

    def _request_approval(self, action, reason=None, payload=None):
        self.ensure_one()
        if self.approval_state == 'pending':
            raise UserError(_('An approval request is already pending for %s.', self.display_name))
        approvers = self._get_approver_users() - self.env.user
        if not approvers:
            raise UserError(_(
                'Approval is required, but no other user is in the "Fiscal Year Manager" group. '
                'Under the four-eyes rule you cannot approve your own request.'))
        self.write({
            'approval_state': 'pending',
            'approval_action': action,
            'approval_requested_by': self.env.user.id,
            'approval_reason': reason or False,
            'approval_payload': payload or {},
        })
        action_label = dict(self._fields['approval_action'].selection)[action]
        note = _('%(user)s requested to %(action)s %(record)s.%(reason)s',
                 user=self.env.user.name, action=action_label.lower(), record=self.display_name,
                 reason=(' ' + _('Reason: %s', reason)) if reason else '')
        for user in approvers:
            self.activity_schedule('mail.mail_activity_data_todo', user_id=user.id,
                                   summary=APPROVAL_SUMMARY, note=note)
        self._log_audit('request', reason=reason, details=_('Requested action: %s', action_label))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'info',
                'message': _('Approval requested from: %s', ', '.join(approvers.mapped('name'))),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def _clear_approval_activities(self):
        self.activity_ids.filtered(lambda a: a.summary == APPROVAL_SUMMARY).unlink()

    def action_approve_request(self):
        if not self.env.user.has_group('tbip_fiscal_year.group_fiscal_year'):
            raise AccessError(_('Only Fiscal Year Managers can approve closing requests.'))
        for rec in self:
            if rec.approval_state != 'pending':
                raise UserError(_('There is no pending request on %s.', rec.display_name))
            if rec.approval_requested_by == self.env.user:
                raise UserError(_('Four-eyes rule: you cannot approve your own request.'))
            action, payload, reason = rec.approval_action, rec.approval_payload or {}, rec.approval_reason
            requester = rec.approval_requested_by
            rec.write({'approval_state': 'approved'})
            rec._clear_approval_activities()
            rec._log_audit('approve', reason=reason, details=_('Requested by %s', requester.name))
            rec.with_context(fiscal_approved=True)._execute_approved_action(action, payload, reason)
            rec.write({
                'approval_state': 'none', 'approval_action': False, 'approval_payload': False,
                'approval_requested_by': False, 'approval_reason': False,
            })
        return True

    def action_reject_request(self):
        if not self.env.user.has_group('tbip_fiscal_year.group_fiscal_year'):
            raise AccessError(_('Only Fiscal Year Managers can reject closing requests.'))
        return self._open_reason_wizard('reject', _('Reject Request'))

    def _reject_request(self, reason):
        for rec in self:
            requester = rec.approval_requested_by
            rec.write({'approval_state': 'rejected', 'approval_payload': False})
            rec._clear_approval_activities()
            rec._log_audit('reject', reason=reason)
            rec.message_post(
                body=_('Request rejected by %(user)s: %(reason)s', user=self.env.user.name, reason=reason),
                partner_ids=requester.partner_id.ids)

    def _open_reason_wizard(self, action, title):
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': 'fiscal.reason.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_action': action,
                'default_res_model': self._name,
                'default_res_ids': self.ids,
            },
        }

    # ------------------------------------------------------------------
    # Audit log
    # ------------------------------------------------------------------
    def _log_audit(self, action, reason=None, details=None):
        Log = self.env['account.fiscal.audit.log'].sudo()
        for rec in self:
            vals = rec._audit_values()
            vals.update({
                'action': action,
                'reason': reason or False,
                'details': details or False,
                'user_id': self.env.user.id,
            })
            Log.create(vals)