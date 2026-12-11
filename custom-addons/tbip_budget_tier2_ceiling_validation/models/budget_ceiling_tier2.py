from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from lxml import etree

# Fields that must NEVER receive a readonly injection.
# Computed/relational infrastructure fields that are already readonly at
# the ORM level, or fields whose value we need the UI to read.
SKIP_READONLY_FIELDS = {
    'name',           # sequence-generated, already readonly="1" in the view
    'state',          # the control field itself
    'currency_id',    # purely informational, always readonly
    'company_id',     # always readonly
}

# Buttons on the main form that create / mutate data.
# Export / print buttons are intentionally left visible.
MUTATION_BUTTONS = {
    'action_fetch_accounts_from_tier1',
}


class BudgetCeilingtier2(models.Model):
    _name = "budget.ceiling.tier2"
    _inherit = ["budget.ceiling.tier2", "tier.validation"]
    _state_from = ["draft", "pending_approval", "approved"]

    _tier_validation_buttons_xpath = "/form/header/field[@name='state']"
    _tier_validation_manual_config = False

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
    ], 'Status', default='draft')

    move_history_ids = fields.One2many(
        'history.move',
        'budget_ceiling_tier2_id',
        string="History"
    )

    validate_label = fields.Char(compute="_compute_tier_labels")
    reject_label = fields.Char(compute="_compute_tier_labels")
    forward_label = fields.Char(compute="_compute_tier_labels")
    return_label = fields.Char(compute="_compute_tier_labels")

    def _compute_tier_labels(self):
        user = self.env.user

        for record in self:
            reviews = record.review_ids.filtered(
                lambda r: r.reviewer_id == user
            )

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

    def action_approve(self):
        for rec in self:
            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved', 'pending_approval']:
                raise UserError(_(
                    "Only Budget Ceiling in 'Approved' or 'Pending Approval' state can be reset to draft."
                ))
            rec.sudo().write({'state': 'draft'})
        return True

    # ------------------------------------------------------------------
    # get_view override — patches the arch at render time.
    #
    # We override get_view (not get_views) so that the patch applies for
    # every form open, whether triggered by a menu action, a smart button,
    # or a programmatic res_id lookup.
    # ------------------------------------------------------------------
    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        res = super().get_view(view_id=view_id, view_type=view_type, **options)

        if view_type != 'form':
            return res

        try:
            arch_str = res['arch']
            if isinstance(arch_str, str):
                arch_str = arch_str.encode('utf-8')
            arch = etree.fromstring(arch_str)
        except Exception:
            return res

        readonly_condition = "state != 'draft'"

        # ----------------------------------------------------------------
        # 1. Inject readonly on top-level <form> fields only.
        #    Skip fields inside a <list> — they are evaluated in the
        #    comodel context where `state` of the parent is not available.
        # ----------------------------------------------------------------
        for node in arch.xpath('//field[@name][not(ancestor::list)]'):
            field_name = node.get('name')
            if not field_name or field_name in SKIP_READONLY_FIELDS:
                continue
            existing = node.get('readonly', '')
            if existing and existing not in ('0', 'False', 'false'):
                node.set('readonly', f"({existing}) or ({readonly_condition})")
            else:
                node.set('readonly', readonly_condition)

        # ----------------------------------------------------------------
        # 2. Apply readonly to the line_ids <list> tag.
        #    The <list> itself is evaluated in the PARENT form context,
        #    so `state` is available here.  This locks:
        #      - inline editing of proposed_amount cells
        #      - the "Details" (fa-arrow-right) buttons inside each row
        #      - row-level create / delete controls
        # ----------------------------------------------------------------
        for node in arch.xpath('//field[@name="line_ids"]/list'):
            existing_ro = node.get('readonly', '')
            if existing_ro and existing_ro not in ('0', 'False', 'false'):
                node.set('readonly', f"({existing_ro}) or ({readonly_condition})")
            else:
                node.set('readonly', readonly_condition)

        # ----------------------------------------------------------------
        # 3. Hide data-mutation buttons when not draft.
        # ----------------------------------------------------------------
        for node in arch.xpath('//button[@name]'):
            btn_name = node.get('name', '')
            if btn_name in MUTATION_BUTTONS:
                existing_inv = node.get('invisible', 'False')
                node.set(
                    'invisible',
                    f"({existing_inv}) or ({readonly_condition})"
                )

        res['arch'] = etree.tostring(arch, encoding='unicode')
        return res

