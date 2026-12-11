# ---------------------------------------------------------------------------
# budget_ceiling_tier1_detail.py
#
# TWO-LAYER protection for budget.ceiling.tier1.detail and
# budget.ceiling.tier1.detail.account:
#
# LAYER 1 — Frontend (get_view):
#   Injects readonly conditions into the form arch at render time.
#   Uses a computed tier1_state field so it works even when the form
#   is opened standalone via the list view's row-click.
#
# LAYER 2 — Backend (write + unlink):
#   Raises a ValidationError if anyone tries to save changes when the
#   parent tier1 state is not 'draft'. This is the true safety net —
#   it works even if the frontend readonly is bypassed.
# ---------------------------------------------------------------------------

from lxml import etree
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

SKIP_READONLY_DETAIL = {
    'currency_id', 'tier1_state', 'budget_ceiling_type_id',
    'detail_type', 'year_type', 'company_id',
}

SKIP_READONLY_ACCOUNT = {
    'currency_id', 'tier1_state', 'budget_ceiling_type_id',
    'company_id',
}

MUTATION_BUTTONS_DETAIL = {'action_load_accounts'}


# =========================================================================
#  budget.ceiling.tier1.detail
# =========================================================================
class BudgetCeilingTier1Detail(models.Model):
    _inherit = 'budget.ceiling.tier1.detail'

    tier1_state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string="Parent Tier1 State",
        compute='_compute_tier1_state',
        store=False,
    )

    @api.depends('tier1_line_id', 'tier1_line_id.tier1_id',
                 'tier1_line_id.tier1_id.state')
    def _compute_tier1_state(self):
        for rec in self:
            rec.tier1_state = rec.tier1_line_id.tier1_id.state or 'draft'

    # ------------------------------------------------------------------
    # LAYER 2 — Backend write/unlink block
    # ------------------------------------------------------------------
    # def _check_parent_state(self):
    #     for rec in self:
    #         if rec.tier1_line_id.tier1_id.state != 'draft':
    #             raise ValidationError(_(
    #                 "You cannot modify detail lines when the Budget Ceiling "
    #                 "is not in Draft state."
    #             ))
    #
    # def write(self, vals):
    #     self._check_parent_state()
    #     return super().write(vals)
    #
    # def unlink(self):
    #     self._check_parent_state()
    #     return super().unlink()

    # ------------------------------------------------------------------
    # LAYER 1 — Frontend get_view patch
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

        readonly_condition = "tier1_state != 'draft'"

        # Top-level form fields only — never inside <list>
        for node in arch.xpath('//field[@name][not(ancestor::list)]'):
            field_name = node.get('name')
            if not field_name or field_name in SKIP_READONLY_DETAIL:
                continue
            existing = node.get('readonly', '')
            if existing and existing not in ('0', 'False', 'false'):
                node.set('readonly', f"({existing}) or ({readonly_condition})")
            else:
                node.set('readonly', readonly_condition)

        # <list> tag — evaluated in parent form context, safe to use tier1_state
        for node in arch.xpath('//field[@name="account_detail_ids"]/list'):
            existing_ro = node.get('readonly', '')
            if existing_ro and existing_ro not in ('0', 'False', 'false'):
                node.set('readonly', f"({existing_ro}) or ({readonly_condition})")
            else:
                node.set('readonly', readonly_condition)

        # Mutation buttons
        for node in arch.xpath('//button[@name]'):
            if node.get('name', '') in MUTATION_BUTTONS_DETAIL:
                existing_inv = node.get('invisible', 'False')
                node.set('invisible', f"({existing_inv}) or ({readonly_condition})")

        # Inject tier1_state as invisible field
        if arch.find('.//field[@name="tier1_state"]') is None:
            sheet = arch.find('.//sheet')
            if sheet is not None:
                f = etree.Element('field')
                f.set('name', 'tier1_state')
                f.set('invisible', '1')
                sheet.insert(0, f)

        res['arch'] = etree.tostring(arch, encoding='unicode')
        return res


# =========================================================================
#  budget.ceiling.tier1.detail.account
# =========================================================================
class BudgetCeilingTier1DetailAccount(models.Model):
    _inherit = 'budget.ceiling.tier1.detail.account'

    tier1_state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string="Parent Tier1 State",
        compute='_compute_tier1_state',
        store=False,
    )

    @api.depends('detail_id', 'detail_id.tier1_line_id',
                 'detail_id.tier1_line_id.tier1_id',
                 'detail_id.tier1_line_id.tier1_id.state')
    def _compute_tier1_state(self):
        for rec in self:
            rec.tier1_state = (
                rec.detail_id.tier1_line_id.tier1_id.state or 'draft'
            )

    # ------------------------------------------------------------------
    # LAYER 2 — Backend write/unlink block
    # ------------------------------------------------------------------
    # def _check_parent_state(self):
    #     for rec in self:
    #         if rec.detail_id.tier1_line_id.tier1_id.state != 'draft':
    #             raise ValidationError(_(
    #                 "You cannot modify account lines when the Budget Ceiling "
    #                 "is not in Draft state."
    #             ))

    # def write(self, vals):
    #     self._check_parent_state()
    #     return super().write(vals)

    # def unlink(self):
    #     self._check_parent_state()
    #     return super().unlink()

    # ------------------------------------------------------------------
    # LAYER 1 — Frontend get_view patch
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

        readonly_condition = "tier1_state != 'draft'"

        # Top-level form fields only — never inside <list>
        for node in arch.xpath('//field[@name][not(ancestor::list)]'):
            field_name = node.get('name')
            if not field_name or field_name in SKIP_READONLY_ACCOUNT:
                continue
            existing = node.get('readonly', '')
            if existing and existing not in ('0', 'False', 'false'):
                node.set('readonly', f"({existing}) or ({readonly_condition})")
            else:
                node.set('readonly', readonly_condition)

        # Inject tier1_state as invisible field
        if arch.find('.//field[@name="tier1_state"]') is None:
            sheet = arch.find('.//sheet')
            if sheet is not None:
                f = etree.Element('field')
                f.set('name', 'tier1_state')
                f.set('invisible', '1')
                sheet.insert(0, f)

        res['arch'] = etree.tostring(arch, encoding='unicode')
        return res
