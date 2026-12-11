from markupsafe import Markup

from odoo import api, fields, models, _


class MonthlyConsolidatedCashPlanMissingT2Wizard(models.TransientModel):
    _name = 'monthly.consolidated.cash.plan.missing.t2.wizard'
    _description = 'Missing Tier II Monthly Cash Plans Warning'

    consolidated_plan_id = fields.Many2one(
        'monthly.consolidated.cash.plan', required=True, readonly=True,
    )
    missing_segment_ids = fields.Many2many(
        'account.analytic.account',
        relation='mccp_missing_t2_wizard_segment_rel',
        column1='wizard_id',
        column2='segment_id',
        string='Missing Tier II Organisations',
        readonly=True,
    )
    missing_segment_names = fields.Text(
        compute='_compute_missing_segment_names',
    )

    @api.depends('missing_segment_ids')
    def _compute_missing_segment_names(self):
        for rec in self:
            rec.missing_segment_names = '\n'.join(
                rec.missing_segment_ids.mapped('complete_name')
            ) or _('None')

    def action_proceed_anyway(self):
        self.ensure_one()
        plan = self.consolidated_plan_id
        plan.message_post(
            body=_(
                "Consolidation proceeded without an approved Monthly Cash "
                "Plan for the following Tier II Organisation(s):\n%(orgs)s"
            ) % {'orgs': '\n'.join(self.missing_segment_ids.mapped('name'))},
            subject=_("Consolidation Proceeded — Missing Tier II Plans"),
        )
        res = plan.with_context(force_consolidate=True).consolidate_monthly_data()
        self._notify_finance_officers()
        return res

    def _notify_finance_officers(self):
        """Send a Discuss notification to the Finance Officers who are
        allowed to see this plan's organisation (segment1)."""
        self.ensure_one()
        group = self.env.ref(
            'tbip_cash_management.group_finance_officer', raise_if_not_found=False
        )
        if not group:
            return

        plan = self.consolidated_plan_id
        if not plan.segment1:
            return

        # Finance Officers allowed to see this plan's organisation (segment1).
        # child_of: a user allowed a parent organisation also covers the
        # organisations under it, same as the segment domains in get_views.
        Analytic = self.env['account.analytic.account'].sudo()
        users = group.sudo().users.filtered(
            lambda u: u.active
            and u != self.env.user
            and u.allowed_segment1_ids
            and Analytic.search_count([
                ('id', '=', plan.segment1.id),
                ('id', 'child_of', u.allowed_segment1_ids.ids),
            ])
        )
        if not users:
            return

        org_items = Markup('').join(
            Markup('<li>%s</li>') % name
            for name in self.missing_segment_ids.mapped('complete_name')
        )
        body = Markup('<p>%s</p><ul>%s</ul>') % (
            _("%(user)s proceeded with the monthly consolidation of %(plan)s "
              "(%(month)s) without an approved Monthly Cash Plan for these "
              "Tier II organisations:") % {
                'user': self.env.user.name,
                'plan': plan.display_name,
                'month': plan.month_display or '',
            },
            org_items,
        )

        plan.sudo().message_notify(
            partner_ids=users.mapped('partner_id').ids,
            subject=_("Monthly consolidation proceeded with missing Tier II "
                      "plans: %s") % plan.display_name,
            body=body,
            record_name=plan.display_name,
            email_layout_xmlid='mail.mail_notification_light',
            model=plan._name,
            res_id=plan.id,
        )

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}