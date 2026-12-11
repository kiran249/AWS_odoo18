# Copyright <2020> PESOL <info@pesol.es>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)

from markupsafe import Markup

from odoo import api, models, fields, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval

# returns False for an unknown xmlid, so no dependency is needed.
REVERSAL_CONFIRM_GROUP = "tbip_payment_processing.group_payment_reversal_confirm"


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "tier.validation"]
    _state_from = ["draft","pending_approval","approved"]
    _state_to = ["posted"]

    _tier_validation_manual_config = False

    is_bill_processing = fields.Boolean(
        string='Bill Processing',
        compute='_compute_is_bill_processing',
        store=True,
    )

    @api.depends('sub_status_id', 'sub_status_id.status_type')
    def _compute_is_bill_processing(self):
        for rec in self:
            rec.is_bill_processing = (
                rec.sub_status_id.status_type == 'ready_to_process'
            )

    move_history_ids=fields.One2many('history.move','move_id',string="History")
    # state = fields.Selection(
    #     selection=[
    #         ('draft', 'Draft'),
    #         ('pending_approval','Pending Approval'),
    #         ('approved','Approved'),
    #         ('posted', 'Posted'),
    #         ('cancel', 'Cancelled'),
    #     ],
    #     string='Status',
    #     required=True,
    #     readonly=True,
    #     copy=False,
    #     tracking=True,
    #     default='draft',
    # )
    state = fields.Selection(
    selection_add=[
            ('draft', 'Draft'),
            ('pending_approval','Pending Approval'),
            ('approved','Approved'),
            ('posted', 'Posted'),
            ('cancel', 'Cancelled')
        ],ondelete={
        'pending_approval': 'set default',
        'approved': 'set default',
        },)
    
    partner_domain = fields.Char(
        compute='_compute_partner_domain_html',
        store=False
    )
    
   
    validate_label = fields.Char(string="Validate Label",compute="_compute_tier_labels")
    reject_label = fields.Char(string="Reject Label",compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")
   
    
    def _check_bill_minimum(self):
        for move in self:
            if move.move_type not in ('in_invoice', 'in_refund'):
                continue
            lines = move.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
            if (
                not (
                    move.bill_type_id
                    and move.bill_type_id.bill_type == "smart_cash_request_settlement_bill"
                )
                and (
                    move.currency_id.is_zero(move.amount_total)
                    or not lines
                )
            ):
                raise ValidationError(_(
                    "Bill '%s' cannot be submitted for approval with a zero amount. "
                    "Please add invoice lines with an amount."
                ) % (
                    move.name if move.name and move.name != '/' else move.display_name
                ))
            

            

           
            
    @api.depends('date', 'auto_post', 'state', 'need_validation','validation_status')
    def _compute_hide_post_button(self):
        for record in self:
            hide_post = (
                record.state != 'approved'
                or (record.auto_post != 'no' and record.date > fields.Date.context_today(record))
            )
            if (
                record.state == 'draft'
                and not record.need_validation
                and not record.company_id.enable_approval_workflow
            ):
                hide_post = False
            
            if record.validation_status == 'rejected':
                hide_post = True

            if (
                record.company_id.enable_approval_workflow
                and record.state != 'approved'
            ):
                hide_post = True

            record.hide_post_button = hide_post

    def _compute_hide_reviews(self):
        """A bill posted at the Ordinator step still has open Treasury
        reviews: keep the reviews and Validate / Reject buttons visible."""
        super()._compute_hide_reviews()
        for rec in self:
            if (
                rec.hide_reviews
                and rec.state == 'posted'
                and rec.review_ids
                and rec.validation_status in ('waiting', 'pending')
            ):
                rec.hide_reviews = False

    def _tier_validation_check_state_on_write(self, vals):
        # Posting from 'Set Bill Ready for Processing' while the Treasury
        # tiers are still open.
        if self.env.context.get('bill_post_under_validation'):
            return
        return super()._tier_validation_check_state_on_write(vals)

    def _get_under_validation_exceptions(self):
        return super()._get_under_validation_exceptions() + ["needed_terms_dirty"]

    def _get_validation_exceptions(self, extra_domain=None, add_base_exceptions=True):
        res = super()._get_validation_exceptions(extra_domain, add_base_exceptions)
        # we need to exclude amount_total,
        # otherwise editing manually the values on lines dirties the field at onchange
        # since it's not in readonly because readonly="not(review_ids)", it's then
        # sent at save, and will override the values set by the user
        # The other exclusions are needed to be able to generate the pdf
        # and send the invoice by email
        am_exceptions = [
            "amount_total",
            "needed_terms_dirty",
            "is_manually_modified",
            "is_move_sent",
            "sending_data",
            "matched_payment_ids",
            "payment_state",
        ]
        return res + am_exceptions

    def _get_to_validate_message_name(self):
        name = super()._get_to_validate_message_name()
        if self.move_type == "in_invoice":
            name = self.env._("Bill")
        elif self.move_type == "in_refund":
            name = self.env._("Refund")
        elif self.move_type == "out_invoice":
            name = self.env._("Invoice")
        elif self.move_type == "out_refund":
            name = self.env._("Credit Note")
        return name

    # def action_post(self):
    #     return super(
    #         AccountMove, self.with_context(skip_validation_check=True)
    #     ).action_post()
   
    def _segments_match(self, tier):
        """Whether this definition applies at all - the gate on need_validation.

        Must follow the same rule as _tier_definition_segments_exact_equal:
        this decides whether the bill needs approval, and request_validation
        is never reached if it says no. Only "does it fit" matters here, not
        which definition is most specific - if any fits, approval is needed.
        """
        self.ensure_one()
        if self._name != "account.move":
            return super()._segments_match(tier)
        source = (
            "segment%s_from" if self.inter_government_transfer else "segment%s"
        )
        return self._tier_definition_segments_fit(self, tier, source)


    @api.depends(
        "review_ids",
        "inter_government_transfer",
        "segment1_from",
        "segment2_from",
        "segment3_from",
        "segment4_from",
        "segment5_from",
        "segment6_from",
        "segment7_from",
        "segment8_from",
        "segment9_from",
        "segment10_from",
    )
    def _compute_need_validation(self):
        super()._compute_need_validation()


    def _tier_definition_segments_exact_equal(self, record, tier):
        """Pick the tier definitions that govern this bill.

        A segment left blank on the definition means "any", and of the
        definitions that fit, only those pinning down the most segments are
        used. So a bill carrying seven segments is governed by the definition
        naming all seven if one exists; failing that the one naming six, and
        so on down to Organisation alone, which is the only segment required
        on both sides. The strict rule this replaces also demanded the bill
        be blank wherever the definition was, so a definition had to exist
        for every combination of segments a bill might carry.
        """
        # An inter-government transfer is matched against the sending side's
        # segments, which live in their own fields.
        source = (
            "segment%s_from"
            if record._name == "account.move" and record.inter_government_transfer
            else "segment%s"
        )

        if not self._tier_definition_segments_fit(record, tier, source):
            return False

        # Most specific wins. The base asks about one definition at a time
        # (request_validation uses .filtered()), so a definition cannot know
        # it is the best answer without looking at the others - hence the
        # search here rather than a ranking step upstream. Every definition
        # tying the top score passes, so an approval chain defined at one
        # level of detail (HOD then Ordinator) is kept intact.
        #
        # Only definitions that could actually govern this bill are ranked.
        # Ranking every definition on account.move let a rule written for
        # another bill type - a Salary Bill rule naming five segments, say -
        # fit this bill's segments, outscore the Organisation-only rule and
        # knock it out, after which the winner failed evaluate_tier() on its
        # own domain and the bill ended up with no definition at all.
        candidates = self.env['tier.definition'].search([
            ('model', '=', record._name),
            ('company_id', 'in', [False] + record._get_company().ids),
        ]).filtered(lambda td: record._tier_definition_is_applicable(td))
        best = max(
            (self._tier_definition_segment_score(candidate)
             for candidate in candidates
             if self._tier_definition_segments_fit(record, candidate, source)),
            default=0,
        )
        return self._tier_definition_segment_score(tier) == best

    def _tier_definition_is_applicable(self, tier):
        """Could this definition govern this bill at all?

        Mirrors the definition_domain test _compute_need_validation applies
        before it looks at segments, so specificity is ranked among the
        definitions that really compete for this document rather than every
        definition registered against account.move.
        """
        self.ensure_one()
        domain_text = tier.definition_domain or ""
        if not domain_text:
            return True
        if (self.move_type and "move_type" in domain_text
                and self.move_type not in domain_text):
            return False
        try:
            domain = safe_eval(domain_text)
        except Exception:
            return True
        # An unsaved bill cannot be searched for; treat the rest of the
        # domain as satisfied rather than dropping the definition.
        if not isinstance(self.id, int):
            return True
        return bool(self.search_count([("id", "=", self.id)] + domain))

    def _tier_definition_segment_score(self, tier):
        """How many of the ten segments a definition pins down."""
        return sum(
            1 for i in range(1, 11) if getattr(tier, f"segment{i}", False)
        )

    def _tier_definition_segments_fit(self, record, tier, source="segment%s"):
        """Does this definition apply to this bill?

        `source` names the fields to read the bill's own segments from, which
        differ for an inter-government transfer.
        """
        for i in range(1, 11):
            tier_value = getattr(tier, f"segment{i}", False)
            if not tier_value:
                continue
            move_value = getattr(record, source % i, False)
            if not move_value or move_value.id != tier_value.id:
                return False
        return True

    def _rejected_tier(self, reviews):
        """Debit Note only: show the reviewer's reject comment in the chatter.
        """
        self.ensure_one()
        to_reject = reviews.filtered(
            lambda r: r.status in ("waiting", "pending")
            and self.env.user in r.reviewer_ids
        )
        # Read everything from the reviews before super(): on a posted bill the
        # on-reject action (Set to Draft) unposts it and deletes the reviews.
        comments = list(dict.fromkeys(to_reject.filtered("comment").mapped("comment")))
        pending_reviews = reviews.filtered(lambda r: r.status == "pending")
        notify = getattr(super(), "_notify_rejected_reviews", None)
        if pending_reviews and notify:
            notify(pending_reviews)
        # The reject notification is already sent: skip the one sent after
        # the reset (it would read the deleted reviews).
        res = super(AccountMove, self.with_context(tbip_reject_notified=True))._rejected_tier(reviews)
        if self.move_type == "in_refund":
            if comments:
                self.message_post(
                    body=Markup("%s<br/><b>%s:</b> %s")
                    % (
                        _("Debit Note rejected by %s.") % self.env.user.name,
                        _("Reason"),
                        ", ".join(comments),
                    ),
                    subtype_xmlid="mail.mt_note",
                )
        return res

    def _notify_rejected_reviews(self, reviews):
        # Already sent by _rejected_tier above, before the reviews were reset.
        if self.env.context.get("tbip_reject_notified"):
            return
        notify = getattr(super(), "_notify_rejected_reviews", None)
        return notify(reviews) if notify else None

    def _validate_tier(self, tiers=False):
        """Debit Note: when the last reviewer is in the Confirm / Post group,
        post the Debit Note right after their approval.
        any vendor credit note (in_refund) is treated as a Debit Note.
        """
        was_validated = self.validation_status == "validated"
        res = super()._validate_tier(tiers)
        is_debit_note = self.move_type == "in_refund"
        # if "is_payment_reversal" in self._fields:
        #     is_debit_note = is_debit_note and self.is_payment_reversal
        if (
            is_debit_note
            and not was_validated
            and self.validation_status == "validated"
            and self.state in ("draft", "pending_approval", "approved")
            and self.env.user.has_group(REVERSAL_CONFIRM_GROUP)
        ):
            self.action_post()
        return res

    def action_post(self):
        if not self.origin_payment_id:
            approval_enabled = self.env['ir.config_parameter'].sudo().get_param(
                'tbip_base.enable_approval_workflow', 'False'
            ) == 'True'
            # # approval_enabled = self.company_id.enable_approval_workflow
            TierDefinition = self.env['tier.definition'].with_context(active_test=True)

            if approval_enabled:
                for rec in self:
                    if isinstance(rec.id, models.NewId):
                        continue

                    tiers = TierDefinition.search([
                        ('active', '=', True),
                        ('model', '=', rec._name),
                    ])

                    # if not tiers:
                    #     raise UserError(_(
                    #         "Approval workflow is enabled, but no matching approval rule is defined for this record. "
                    #         "Posting is blocked until a matching approval rule is available."
                    #     ))

                    matching_tiers = []

                    for tier in tiers:
                        if rec._name == 'account.move':
                            if hasattr(rec, 'move_type') and rec.move_type:
                                if "move_type" in (tier.definition_domain or "") and rec.move_type not in (tier.definition_domain or ""):
                                    continue


                        if rec._name != 'res.partner':
                            if not rec._segments_match(tier):
                                continue

                        # matching_tiers.append(tier)
                        #
                        # try:
                        #     rec.evaluate_tier(tier)
                        # except Exception:
                        #     raise
                        try:
                            if rec.evaluate_tier(tier):
                                matching_tiers.append(tier)
                        except Exception:
                            raise

                    # if tiers and not matching_tiers:
                    #     raise UserError(_(
                    #         "Approval workflow is enabled, but no matching approval rule is defined for this record. "
                    #         "Posting is blocked until a matching approval rule is available."
                    #     ))
        res = super(AccountMove, self.with_context(skip_validation_check=True)).action_post()
        return res
       
    def _send_bill_approval_notification(self, sub_status):
        """In-app (Inbox) notification only — no email — to Treasury Operation Officers."""
        self.ensure_one()
        if not sub_status or sub_status.status_type != 'active':
            return

        officers = self.env.ref(
            'tbip_bill_processing.group_treasury_operation_officers'
        ).users
        partners = officers.partner_id
        if not partners:
            return

        body = _(
            "Bill No. %(name)s was posted and %(sub)s.",
            name=self.display_name, sub=sub_status.display_name,
        )

        # Create the message + inbox notifications directly. Because we bypass
        # message_post/_notify_thread, the mail email pipeline is never invoked,
        # so no email is sent regardless of each user's notification preference.
        message = self.env['mail.message'].create({
            'model': self._name,
            'res_id': self.id,
            'message_type': 'notification',
            'subtype_id': self.env.ref('mail.mt_note').id,
            'author_id': self.env.user.partner_id.id,
            'body': body,
        })
        self.env['mail.notification'].create([{
            'mail_message_id': message.id,
            'res_partner_id': partner.id,
            'notification_type': 'inbox',
        } for partner in partners])

        # Persist for the Notifications menu
        self.env['bill.notification'].sudo().create({
            'move_id': self.id,
            'sub_status_id': sub_status.id,
            'partner_ids': [(6, 0, partners.ids)],
            'body': body,
        })    
        
    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['posted','approved','pending_approval','cancel']:
                raise UserError(_("Only entries in 'Posted', 'Approved' or 'Pending Approval' state can be reset to draft."))
            if rec.state == 'posted':
                # Unpost properly so the journal entries and obligation are reversed.
                rec.sudo().button_draft()
            SubStatus = self.env['sub.status']
            active_sub_status = SubStatus.search([
                ('status_type', '=', 'new'),
                ('model_ids.model', '=', rec._name),
            ], limit=1)
            rec.sudo().write({'state': 'draft','sub_status_id': active_sub_status.id if active_sub_status else rec.sub_status_id.id})
        return True

    def bill_ready_for_process(self):
        """
        Used by the 'Set Bill Ready for Processing' server action, and also
        wired as the Post Approve Action on tier definitions second tier before going
        to the bill processing.
        """
        for rec in self:
            if rec.state == 'posted':
                # Already posted at the Ordinator step; the action runs again
                # on every later approval.
                continue
            SubStatus = self.env['sub.status']
            active_sub_status = SubStatus.search([
                ('status_type', '=', 'ready_to_process'),
                ('model_ids.model', '=', rec._name),
            ], limit=1)
            if (rec.company_id.enable_budget_control and rec.move_type in ('entry', 'in_invoice', 'in_refund')):
                rec.sudo().action_check_budget()
            if (rec.company_id.enable_cash_plan_control and rec.move_type in ('entry', 'in_invoice', 'in_refund')):
                rec.action_check_monthly_cash_plan()
            if rec.state != 'pending_approval':
                raise UserError(_(
                    "Only entries in 'Pending Approval'  state "
                    "can be moved to processing the bill."
                ))
            rec.sudo().write({'sub_status_id': active_sub_status.id if active_sub_status else rec.sub_status_id.id})
            if rec.bill_type_id.bill_type == "smart_cash_request_settlement_bill":
                rec.sudo().write({
                'state': 'approved'
            })


            # Post the bill here (journal entries and obligation) without
            # closing the approval: the Treasury tiers stay open.
            if self.bill_type_id.bill_type != "smart_cash_request_settlement_bill":
                rec.sudo().with_context(bill_post_under_validation=True).action_post()
            rec._notify_treasury_users()
        return True
    
    def action_approve(self):
        for rec in self:
            if rec.state == 'posted':
                # Already posted at the Ordinator step: nothing to change.
                continue
            if rec.state not in ('pending_approval'):
                raise UserError(_(
                    "Only entries in 'Pending Approval' "
                    "state can be approved."
                ))


            rec.sudo().write({
                'state': 'approved'
            })
        return True
    
    def action_approve_final(self):
        for rec in self:
            if rec.state not in ('pending_approval', 'posted'):
                raise UserError(_(
                    "Only entries in 'Pending Approval' "
                    "state can be approved."
                ))


            SubStatus = self.env['sub.status']
            active_sub_status = SubStatus.search([
                ('status_type', '=', 'active'),
                ('model_ids.model', '=', rec._name),
            ], limit=1)
            sub_status_id = active_sub_status.id if active_sub_status else rec.sub_status_id.id
            if rec.state == 'posted':
                # Posted at the Ordinator step: only the sub status moves on.
                rec.sudo().write({'sub_status_id': sub_status_id})
            else:
                rec.sudo().write({
                    'state': 'approved',
                    'sub_status_id': sub_status_id,
                })
                rec.action_post()
            rec._send_bill_approval_notification(active_sub_status)
        return True
    
    def action_ordinator_approve(self):
        for rec in self:
            if rec.state not in ('pending_approval'):
                raise UserError(_(
                    "Only entries in 'Pending Approval' "
                    "state can be approved."
                ))
            if (rec.company_id.enable_budget_control and rec.move_type in ('entry', 'in_invoice', 'in_refund')):
                rec.sudo().action_check_budget()
            if (rec.company_id.enable_cash_plan_control and rec.move_type in ('entry', 'in_invoice', 'in_refund')):
                rec.action_check_monthly_cash_plan()

            rec.sudo().write({
                'state': 'approved'
            })
        return True
   
            
    


    
    
    # @api.depends('move_type')
    # def _compute_partner_domain_html(self):
    #     for rec in self:
    #         if rec.move_type in ('in_invoice', 'in_refund'):   
    #             domain = "[('state','=','approved')," \
    #                      "('supplier_rank','>',0)," \
    #                      "('sub_status_id.status_type','=','active')," \
    #                      "'|',('parent_id','=',False),('is_company','=',True)]"
    #         elif rec.move_type in ('out_invoice', 'out_refund'):
    #             domain = "[('state','=','approved')," \
    #                      "('customer_rank','>',0)," \
    #                      "('sub_status_id.status_type','=','active')," \
    #                      "'|',('parent_id','=',False),('is_company','=',True)]"
    #         else:
    #             domain = "[('state','=','approved')," \
    #                      "('sub_status_id.status_type','=','active')," \
    #                      "'|',('parent_id','=',False),('is_company','=',True)]"
    #
    #         rec.partner_domain = domain
    
    @api.depends('move_type')
    def _compute_partner_domain_html(self):
        today = fields.Date.today()
    
        for rec in self: 
            date_domain = (
                f"('valid_from','<=','{today}'),"
                f"('valid_to','>=','{today}'),"
            )
    
            if rec.move_type in ('in_invoice', 'in_refund'):
                domain = "[('state','=','approved')," \
                         "('supplier_rank','>',0)," \
                         "('sub_status_id.status_type','=','active')," \
                         + date_domain + \
                         "'|',('parent_id','=',False),('is_company','=',True)]"
    
            elif rec.move_type in ('out_invoice', 'out_refund'):
                domain = "[('state','=','approved')," \
                         "('customer_rank','>',0)," \
                         "('sub_status_id.status_type','=','active')," \
                         + date_domain + \
                         "'|',('parent_id','=',False),('is_company','=',True)]"
    
            else:
                domain = "[('state','=','approved')," \
                         "('sub_status_id.status_type','=','active')," \
                         + date_domain + \
                         "'|',('parent_id','=',False),('is_company','=',True)]"
    
            rec.partner_domain = domain
        
        
    def _compute_tier_labels(self):
        user = self.env.user
    
        for record in self:
            reviews = record.review_ids.filtered(lambda r: r.reviewer_id == user)
            
              
            tier_def = reviews[:1].definition_id or record.review_ids[:1].definition_id
            
    
            if tier_def:
                record.validate_label = tier_def.validate_button_label or "Validate"
                record.reject_label = tier_def.reject_button_label or "Reject"
                record.forward_label = tier_def.forward_button_label or "Forward"
                record.return_label = tier_def.return_button_label or "Return"
            else:
                record.validate_label = "Validate"
                record.reject_label = "Reject"
                record.forward_label = "Forward"
                record.return_label = "Return"
