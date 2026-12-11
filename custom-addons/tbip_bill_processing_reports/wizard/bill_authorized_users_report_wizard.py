from odoo import api, models, fields, _

# Treasury / payment groups that execute bills, by xmlid.
EXECUTION_GROUPS = [
    'tbip_bill_processing.group_treasury_inspection_officer',
    'tbip_bill_processing.group_treasury_operation_officers',
    'tbip_bill_processing.group_central_treasury',
    'tbip_bill_processing.group_provincial_treasury',
    'tbip_bill_processing.group_district_treasury',
    'tbip_bill_processing.group_self_processing',
    'tbip_payment_processing.group_payment_reversal_initiator',
    'tbip_payment_processing.group_payment_reversal_approver',
    'tbip_payment_processing.group_payment_reversal_confirm',
]


class BillAuthorizedUsersReportWizard(models.TransientModel):
    """T4609: users authorized for bill execution: members of the treasury
    and payment groups, and the approvers of the bill approval setup."""
    _name = 'bill.authorized.users.report.wizard'
    _inherit = ['bill.processing.report.mixin']
    _description = 'Bill Execution Authorized Users Report Wizard'

    _report_title = 'Bill Execution Authorized Users'
    _report_content_field = 'authorized_users_content'
    _report_action = 'tbip_bill_processing_reports.action_report_bill_authorized_users'
    _report_filename = 'Bill_Execution_Authorized_Users'

    department_id = fields.Many2one(
        'account.analytic.account', string='Organization',
        domain="[('plan_id.segments', '=', 'segment1')]",
        help="Leave empty for all organizations. Users and approval steps of the "
             "organization, its sub units and its parent units are listed.")
    filter_label = fields.Char(string='Filters (Label)', compute='_compute_filter_label')

    pdf_template_id = fields.Many2one(
        domain=[('model_name', '=', 'bill.authorized.users.report.wizard')],
        default=lambda self: self._default_pdf_template())
    # Placeholder for the PDF template: {{object.authorized_users_content}}
    authorized_users_content = fields.Char(string='Authorized Users Table')

    @api.depends('department_id')
    def _compute_filter_label(self):
        for rec in self:
            rec.filter_label = rec._build_filter_label(['department_id'])

    def _related_orgs(self):
        """The organization with its sub units and parent units."""
        if not self.department_id:
            return False
        AA = self.env['account.analytic.account'].sudo()
        return AA.search([('id', 'child_of', self.department_id.id)]) | \
            AA.search([('id', 'parent_of', self.department_id.id)])

    def _org_names(self, orgs, limit=3):
        names = orgs.mapped('display_name')
        if len(names) > limit:
            return ', '.join(names[:limit]) + _(' (+%s more)') % (len(names) - limit)
        return ', '.join(names)

    def _group_rows(self):
        orgs = self._related_orgs()
        rows = []
        for xmlid in EXECUTION_GROUPS:
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if not group:
                continue
            users = group.sudo().users.filtered(lambda u: u.active and not u.share)
            for user in users.sorted('name'):
                allowed = user.allowed_segment1_ids if 'allowed_segment1_ids' in user._fields \
                    else self.env['account.analytic.account']
                if orgs and allowed and not (allowed & orgs):
                    continue
                rows.append({
                    'group': group.full_name,
                    'user': user.name,
                    'login': user.login,
                    'organizations': self._org_names(allowed) if allowed else _('All'),
                })
        return rows

    def _approver_names(self, definition):
        if definition.review_type == 'individual':
            return definition.reviewer_id.name or ''
        if definition.review_type == 'group':
            users = definition.reviewer_group_id.sudo().users.filtered('active')
            return '%s: %s' % (definition.reviewer_group_id.name or '',
                               ', '.join(users.mapped('name')))
        return _('From the bill (%s)') % (definition.reviewer_field_id.field_description or '')

    def _definition_rows(self):
        orgs = self._related_orgs()
        domain = [('model', '=', 'account.move')]
        definitions = self.env['tier.definition'].sudo().search(domain, order='segment1, sequence, name')
        rows = []
        for definition in definitions:
            if orgs and definition.segment1 and definition.segment1 not in orgs:
                continue
            rows.append({
                'organization': definition.segment1.display_name or _('All'),
                'sequence': definition.sequence,
                'step': definition.name or '',
                'validated_by': self._selection_label(definition, 'review_type'),
                'approvers': self._approver_names(definition),
            })
        return rows

    def _get_columns(self):
        return [
            (_('No'), 'no', 'no'),
            (_('Group'), 'group', 'text'),
            (_('User'), 'user', 'text'),
            (_('Login'), 'login', 'text'),
            (_('Allowed Organizations'), 'organizations', 'text'),
        ]

    def _get_sections(self):
        self.ensure_one()
        return [
            {'title': _('Treasury and Payment Users'),
             'rows': self._number_rows(self._group_rows())},
            {'title': _('Bill Approval Steps'),
             'rows': self._number_rows(self._definition_rows()),
             'columns': [
                 (_('No'), 'no', 'no'),
                 (_('Organization'), 'organization', 'text'),
                 (_('Sequence'), 'sequence', 'int'),
                 (_('Approval Step'), 'step', 'text'),
                 (_('Validated By'), 'validated_by', 'text'),
                 (_('Approvers'), 'approvers', 'text'),
             ]},
        ]

    def _number_rows(self, rows):
        for no, row in enumerate(rows, start=1):
            row['no'] = no
        return rows
