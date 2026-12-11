import logging

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class TierValidation(models.AbstractModel):
    _inherit = "tier.validation"

    revision_request_ids = fields.One2many(
        comodel_name='revision.request',
        compute='_compute_revision_request_ids',
        string='Revision Requests',
    )
    revision_request_count = fields.Integer(
        compute='_compute_revision_request_ids',
    )
    has_pending_revision_request = fields.Boolean(
        compute='_compute_revision_request_ids',
    )
    revision_request_last_state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        compute='_compute_revision_request_ids',
        string='Latest Revision Request Status',
    )
    revision_request_last_name = fields.Char(
        compute='_compute_revision_request_ids',
    )
    allow_revision_request_for_current_review = fields.Boolean(
        compute='_compute_allow_revision_request_for_current_review',
    )

    # True only when this source record has a revision request that is
    # approved AND not yet consumed. tbip_revision's generated "Create
    # Revision" button reads this field (when present) to gate visibility:
    # the button appears only while an approved-unconsumed RR exists, and
    # disappears again once the revision has been created (consumed=True).
    revision_allowed = fields.Boolean(
        compute='_compute_revision_allowed',
    )
    active_revision_request_id = fields.Many2one(
        'revision.request',
        compute='_compute_revision_allowed',
        string='Approved Revision Request',
        help='The approved, not-yet-consumed revision request that authorises '
             'creating a revision on this record.',
    )

    @api.depends('review_ids')
    def _compute_revision_request_ids(self):
        RevisionRequest = self.env['revision.request'].sudo()
        for rec in self:
            if rec._name == 'revision.request' or not rec.id:
                rec.revision_request_ids = False
                rec.revision_request_count = 0
                rec.has_pending_revision_request = False
                rec.revision_request_last_state = False
                rec.revision_request_last_name = False
                continue
            rrs = RevisionRequest.search([
                ('source_model', '=', rec._name),
                ('source_res_id', '=', rec.id),
            ])
            rec.revision_request_ids = rrs
            rec.revision_request_count = len(rrs)
            rec.has_pending_revision_request = bool(
                rrs.filtered(lambda r: r.validation_status == 'pending')
            )
            # Pick the most relevant revision request to surface on the source
            # record. Priority: pending approval > rejected > approved. Drafts
            # are ignored so a fresh draft RR never masks a rejected one.
            display_rr = False
            for st in ('pending_approval', 'rejected', 'approved'):
                match = rrs.filtered(lambda r, s=st: r.state == s)
                if match:
                    display_rr = match.sorted('id', reverse=True)[:1]
                    break
            rec.revision_request_last_state = display_rr.state if display_rr else False
            rec.revision_request_last_name = display_rr.name if display_rr else False

    @api.depends('review_ids')
    def _compute_revision_allowed(self):
        RevisionRequest = self.env['revision.request'].sudo()
        for rec in self:
            if rec._name == 'revision.request' or not rec.id:
                rec.revision_allowed = False
                rec.active_revision_request_id = False
                continue
            approved = RevisionRequest.search([
                ('source_model', '=', rec._name),
                ('source_res_id', '=', rec.id),
                ('state', '=', 'approved'),
                ('consumed', '=', False),
            ], order='id desc', limit=1)
            rec.active_revision_request_id = approved.id if approved else False
            rec.revision_allowed = bool(approved)

    @api.depends('review_ids', 'review_ids.status', 'review_ids.definition_id.allow_revision_request', 'validation_status')
    def _compute_allow_revision_request_for_current_review(self):
        for rec in self:
            if rec._name == 'revision.request':
                rec.allow_revision_request_for_current_review = False
                continue
            pending = rec.review_ids.filtered(lambda r: r.status == 'pending')
            if pending:
                # Source is under review -> use the pending tier definitions.
                rec.allow_revision_request_for_current_review = any(
                    pending.mapped('definition_id.allow_revision_request')
                )
            elif rec.validation_status == 'validated':
                # Source is fully approved -> fall back to the approved tier
                # definitions so a revision request can still be raised.
                approved = rec.review_ids.filtered(lambda r: r.status == 'approved')
                rec.allow_revision_request_for_current_review = any(
                    approved.mapped('definition_id.allow_revision_request')
                )
            else:
                rec.allow_revision_request_for_current_review = False

    def action_create_revision_request(self):
        self.ensure_one()
        return self.env['revision.request'].action_open_form_for_source(self)

    def action_open_revision_requests(self):
        self.ensure_one()
        return {
            'name': _('Revision Requests'),
            'type': 'ir.actions.act_window',
            'res_model': 'revision.request',
            'view_mode': 'list,form',
            'domain': [
                ('source_model', '=', self._name),
                ('source_res_id', '=', self.id),
            ],
            'context': {
                'default_source_model': self._name,
                'default_source_res_id': self.id,
            },
        }

    def validate_tier(self):
        """Block parent validation when there are pending RRs against it.

        Additionally, for revision.request records: if this approval click
        will FINALISE the request (last pending review) and a governing tier
        definition has auto_create_revision_on_approval set, first present a
        confirmation dialog (mirroring the manual Create Revision wizard).
        The wizard re-invokes this method with skip_auto_revision_confirm=True.
        """
        # Confirmation gate for auto-revision RRs (skipped when the wizard
        # already confirmed, and when explicitly bypassed).
        if not self.env.context.get("skip_auto_revision_confirm"):
            confirm_rrs = self.env["revision.request"]
            for rec in self:
                if (
                    rec._name == "revision.request"
                    and rec.source_state_at_request == "approved"
                    and rec._auto_revision_enabled()
                    and rec._is_final_approval_for(self.env.user)
                ):
                    confirm_rrs |= rec
            if confirm_rrs:
                if len(confirm_rrs) != len(self) or len(self) != 1:
                    # Keep semantics simple: only single-record final approvals
                    # get the dialog. Fall through otherwise.
                    pass
                else:
                    return confirm_rrs._action_confirm_auto_revision()

        for rec in self:
            if rec._name == 'revision.request':
                continue
            pending_rrs = self.env['revision.request'].search([
                ('source_model', '=', rec._name),
                ('source_res_id', '=', rec.id),
                ('validation_status', '=', 'pending'),
            ])
            if pending_rrs:
                raise ValidationError(_(
                    "Cannot validate this record while revision requests are "
                    "pending. Please approve or reject them first:\n%s"
                ) % "\n".join(pending_rrs.mapped('name')))
        return super().validate_tier()

    def _is_final_approval_for(self, user):
        """Return True if validating the current user's pending review(s) would
        leave no other pending reviews - i.e. this click fully approves the RR.

        A review is considered clearable by this user if it is pending and the
        user is an allowed reviewer for it (mirrors OCA can_review semantics
        via reviewer_ids)."""
        self.ensure_one()
        pending = self.review_ids.filtered(lambda r: r.status == "pending")
        if not pending:
            return False
        clearable = pending.filtered(
            lambda r: user in r.reviewer_ids or user == r.reviewer_id
        )
        if not clearable:
            return False
        remaining = pending - clearable
        return not remaining

    def _action_confirm_auto_revision(self):
        """Open the confirmation dialog before finalising an auto-revision RR."""
        return {
            "name": _("Approve & Create Revision"),
            "type": "ir.actions.act_window",
            "res_model": "revision.request.approve.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_revision_request_ids": [(6, 0, self.ids)],
            },
        }

    def _validate_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._validate_tier(reviews)
        for rec in self:
            if rec._name == "revision.request":
                rec._create_revision_request_history_entry(pending_reviews, status="approved")
                if rec.validation_status != "validated":
                    # Not the final approval yet - nothing to branch on.
                    continue

                # Branch on the source record's state AT THE TIME THIS RR WAS
                # RAISED (snapshotted in source_state_at_request):
                #   * 'approved' + tier flag on -> run the ACTUAL revision
                #     (archive old + create -NN draft copy). The source is
                #     archived, so we do NOT also restart it.
                #   * otherwise ('pending', or flag off) -> just restart the
                #     source so it goes back to Draft for edits. No revision
                #     copy is created.
                #
                # We gate on validation_status (recomputed inside
                # super()._validate_tier above), NOT on the custom `state`
                # field, because `state` is written to 'approved' by the
                # separate "Set to Approve" post-approve action which runs
                # AFTER this method.
                do_revision = (
                    rec.source_state_at_request == "approved"
                    and rec._auto_revision_enabled()
                )
                if do_revision:
                    # When the approval came through the confirmation wizard,
                    # the wizard runs the revision at TOP LEVEL (see
                    # revision.request.approve.wizard.action_confirm) so engine
                    # errors surface and the returned action navigates to the
                    # new revision. Running it here (nested in the tier write)
                    # would swallow UserErrors and discard the action - which
                    # is exactly why the revision appeared to silently fail.
                    # So skip when the wizard signalled defer_auto_revision.
                    if not self.env.context.get("defer_auto_revision"):
                        rec._run_auto_create_revision()
                elif rec.source_model and rec.source_res_id:
                    source = self.env[rec.source_model].browse(
                        rec.source_res_id
                    ).exists()
                    if source and hasattr(source, "restart_validation"):
                        source.sudo().restart_validation()
        return res

    def _auto_revision_enabled(self):
        """True if ANY tier definition governing this revision request's SOURCE
        model has both ``allow_revision_request`` and
        ``auto_create_revision_on_approval`` set.

        The flag is configured per source model (on the source model's tier
        definitions), so different models can independently opt in to automatic
        revision creation on approval."""
        self.ensure_one()
        if self._name != "revision.request":
            return False
        if not self.source_model:
            return False
        defs = self.env["tier.definition"].sudo().search([
            ("model", "=", self.source_model),
            ("allow_revision_request", "=", True),
            ("auto_create_revision_on_approval", "=", True),
        ], limit=1)
        return bool(defs)

    def _run_auto_create_revision(self):
        """Run the Create Revision action on this RR's source record via the
        shared revision engine. No-op if the source model isn't revision-
        enabled or the record is missing. The engine archives the source,
        creates the -NN draft copy, and consumes this RR (one-shot).

        Errors from the engine (e.g. wrong state, domain not met) are NOT
        swallowed - they surface to the user so the approval isn't silently
        left without a revision."""
        self.ensure_one()
        if self._name != "revision.request":
            return
        if not (self.source_model and self.source_res_id):
            _logger.info(
                "Auto-revision skipped for RR %s: no source record.", self.name
            )
            return
        source = self.env[self.source_model].browse(self.source_res_id).exists()
        if not source:
            _logger.info(
                "Auto-revision skipped for RR %s: source %s,%s not found.",
                self.name, self.source_model, self.source_res_id,
            )
            return
        config = self.env["revision.config"].sudo()._get_for_model(self.source_model)
        if not config:
            _logger.info(
                "Auto-revision skipped for RR %s: no revision.config for %s.",
                self.name, self.source_model,
            )
            return
        _logger.info(
            "Auto-revision running for RR %s on %s,%s (source state=%s).",
            self.name, self.source_model, self.source_res_id,
            self.source_state_at_request,
        )
        return config.with_context(
            consume_revision_request_id=self.id
        ).create_revision(
            source.sudo(),
            comment=_("Auto-generated on revision request approval: %s")
            % self.name,
        )

    def _rejected_tier(self, reviews):
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        res = super()._rejected_tier(reviews)
        for rec in self:
            if rec._name == "revision.request":
                rec._create_revision_request_history_entry(pending_reviews, status="rejected")
        return res

    def _create_revision_request_history_entry(self, reviews, status):
        for rec in self:
            existing_sequences = rec.move_history_ids.mapped("sequence")
            next_sequence = max(existing_sequences or [0]) + 1

            for review in reviews:
                rec.move_history_ids.create({
                    'revision_request_id': rec.id,
                    'sequence': next_sequence,
                    'requested_by': review.requested_by.id,
                    'description': review.definition_id.name,
                    'status': status,
                    'todo_by': review.reviewer_id.id,
                    'done_by': rec.env.user.id,
                    'validation_date': fields.Datetime.now(),
                    'comment': review.comment or '',
                })
                next_sequence += 1

    def request_validation(self):
        res = super().request_validation()
        for rec in self:
            if rec._name == "revision.request":
                rec._create_revision_request_history_entry_request()
                if rec.state not in ("pending_approval", "approved"):
                    rec.sudo().write({"state": "pending_approval"})
        return res

    def _create_revision_request_history_entry_request(self):
        """Create revision request history entry when sent for validation."""
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "revision_request_id": self.id,
            "sequence": next_sequence,
            "description": "Requested for Approval",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def restart_validation(self):
        res = super().restart_validation()
        for rec in self:
            if rec._name == "revision.request":
                rec._create_revision_request_history_entry_restart()
                if rec.state != "draft":
                    rec.sudo().write({"state": "draft"})
        return res

    def _create_revision_request_history_entry_restart(self):
        """Create revision request history record when validation is restarted."""
        self.ensure_one()
        existing_sequences = self.move_history_ids.mapped("sequence")
        next_sequence = max(existing_sequences or [0]) + 1

        self.move_history_ids.create({
            "revision_request_id": self.id,
            "sequence": next_sequence,
            "description": "Approval Restarted",
            "done_by": self.env.user.id,
            "validation_date": fields.Datetime.now(),
        })

    def _get_history_relation_field(self, model):
        """Supporting function for forward."""
        res = super()._get_history_relation_field(model)
        if model == 'revision.request':
            return 'revision_request_id'
        return res
