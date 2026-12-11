from odoo import models, fields, api


class RevisionRequest(models.Model):
    _name = 'revision.request'
    _description = 'Revision Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Name', readonly=True, copy=False, default='New')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], string='Status', default='draft', index=True, copy=False, tracking=True)

    # Set True once this approved request has been used to spawn a revision on
    # the source record. Enforces one-shot semantics: one approved Revision
    # Request yields exactly one revision. Once consumed, the source record no
    # longer shows the Create Revision button for this request.
    consumed = fields.Boolean(
        string='Consumed', default=False, copy=False, readonly=True, tracking=True,
        help='Marked when an approved revision request has been used to '
             'create a revision on its source record.',
    )

    requestor_id = fields.Many2one(
        'res.users', string='Requestor', required=True,
        default=lambda self: self.env.user, tracking=True,
    )

    requested_to_id = fields.Many2one(
        'res.users', string='Requested To', tracking=True,domain="[('id', 'in', allowed_requested_to_ids)]"
    )

    allowed_requested_to_ids = fields.Many2many(
        'res.users',
        string='Allowed Approvers',
        compute='_compute_allowed_requested_to_ids',
        help='Users who are reviewers (Todo by) on the source record. '
             'Only these users can be selected in Requested To.',
    )

    requested_date = fields.Date(
        string='Requested Date',
        default=fields.Date.context_today, required=True,
    )

    description = fields.Text(
        string='Reason / Description', required=True,
        help='Mention details on why this revision needs to be made.',
    )

    # Link back to the source record being revised
    source_model = fields.Char(string='Source Model', readonly=True, copy=False)
    source_res_id = fields.Integer(string='Source Record ID', readonly=True, copy=False)

    # Snapshot of the source record's validation state at the moment this
    # revision request was raised. This drives what happens on approval:
    #   * 'approved' - source was fully validated -> the actual revision
    #     process runs on approval (archive old + create -NN draft copy),
    #     provided the tier flag is also enabled.
    #   * 'pending'  - source was still under review -> approval simply sends
    #     the source back to Draft (restart), no revision copy.
    #   * 'other'    - anything else (e.g. draft) -> no revision copy.
    source_state_at_request = fields.Selection(
        [
            ('pending', 'Pending Approval'),
            ('approved', 'Approved'),
            ('other', 'Other'),
        ],
        string='Source State When Requested',
        readonly=True, copy=False,
        help='The validation state of the source record at the time this '
             'revision request was created. Determines whether approving the '
             'request restarts the source or creates an actual revision.',
    )
    source_name = fields.Char(
        string='Source Record',
        compute='_compute_source_name', store=True,
    )

    @api.depends('source_model', 'source_res_id')
    def _compute_source_name(self):
        for rec in self:
            if rec.source_model and rec.source_res_id:
                source = self.env[rec.source_model].browse(rec.source_res_id).exists()
                rec.source_name = source.display_name if source else False
            else:
                rec.source_name = False

    @api.depends('source_model', 'source_res_id')
    def _compute_allowed_requested_to_ids(self):
        for rec in self:
            users = self.env['res.users']
            if rec.source_model and rec.source_res_id \
                    and rec.source_model in self.env:
                source = self.env[rec.source_model].browse(
                    rec.source_res_id
                ).exists()
                if source and 'review_ids' in source._fields:
                    users = source.review_ids.mapped('reviewer_ids')
            rec.allowed_requested_to_ids = users

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('revision.request') or 'New'
            # Backfill the source-state snapshot if the caller didn't provide it
            # (e.g. RR created outside the standard form-open action).
            if not vals.get('source_state_at_request') and vals.get('source_model') \
                    and vals.get('source_res_id'):
                source = self.env[vals['source_model']].browse(
                    vals['source_res_id']
                ).exists()
                vals['source_state_at_request'] = self._resolve_source_state(source)
        return super().create(vals_list)

    @api.model
    def _default_requested_to_for_source(self, source_record):
        """Resolve who should approve this revision request based on the source record."""
        if not source_record:
            return False
        # If source has a pending review, route to that pending reviewer
        pending = source_record.review_ids.filtered(lambda r: r.status == 'pending')
        if pending:
            reviewers = pending.sorted('sequence').mapped('reviewer_ids')
            return reviewers[:1].id if reviewers else False
        # If source is fully approved, route to the last user who validated
        if getattr(source_record, 'validation_status', False) == 'validated':
            approved = source_record.review_ids.filtered(lambda r: r.status == 'approved')
            last_approved = approved.sorted('reviewed_date', reverse=True)[:1]
            return last_approved.done_by.id if last_approved.done_by else False
        return False

    @api.model
    def _resolve_source_state(self, source_record):
        """Map a source record's current validation state to the snapshot value
        stored on the revision request."""
        if not source_record:
            return 'other'
        pending = source_record.review_ids.filtered(lambda r: r.status == 'pending')
        if pending:
            return 'pending'
        if getattr(source_record, 'validation_status', False) == 'validated':
            return 'approved'
        return 'other'

    @api.model
    def action_open_form_for_source(self, source_record):
        """Open the RR form pre-filled with values from the source record."""
        requested_to = self._default_requested_to_for_source(source_record)
        return {
            'name': 'Create Revision Request',
            'type': 'ir.actions.act_window',
            'res_model': 'revision.request',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_source_model': source_record._name,
                'default_source_res_id': source_record.id,
                'default_requested_to_id': requested_to,
                'default_source_state_at_request':
                    self._resolve_source_state(source_record),
            },
        }
