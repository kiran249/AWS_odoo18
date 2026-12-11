from lxml import etree
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

SYSTEM_FIELDS = {
    'tier2_state',
    '__last_update',
    'write_date',
    'write_uid',
}

SKIP_READONLY_ORG = {
    'tier2_state',
    'currency_id',
    'company_id',
    'budget_ceiling_type_id',
}


class BudgetCeilingTier2Organization(models.Model):
    _inherit = 'budget.ceiling.tier2.organization'

    tier2_state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string="Parent Tier2 State",
        compute='_compute_tier2_state',
        store=False,
    )

    @api.depends('tier2_line_id', 'tier2_line_id.tier2_id', 'tier2_line_id.tier2_id.state')
    def _compute_tier2_state(self):
        for rec in self:
            rec.tier2_state = rec.tier2_line_id.tier2_id.state or 'draft'

    # ------------------------------------------------------------------
    # Backend block — true safety net regardless of how form is opened
    # ------------------------------------------------------------------
    # def _check_parent_state(self, vals):
    #     if not (vals.keys() - SYSTEM_FIELDS):
    #         return
    #     for rec in self:
    #         if rec.line_id.tier2_id.state != 'draft':
    #             raise ValidationError(_(
    #                 "You cannot modify organization lines when the Budget "
    #                 "Ceiling Tier2 is not in Draft state."
    #             ))
    #
    # def write(self, vals):
    #     self._check_parent_state(vals)
    #     return super().write(vals)
    #
    # def unlink(self):
    #     for rec in self:
    #         if rec.line_id.tier2_id.state != 'draft':
    #             raise ValidationError(_(
    #                 "You cannot delete organization lines when the Budget "
    #                 "Ceiling Tier2 is not in Draft state."
    #             ))
    #     return super().unlink()

    # ------------------------------------------------------------------
    # Frontend get_view — makes form fields readonly when not draft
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

        readonly_condition = "tier2_state != 'draft'"

        # Top-level form fields only — never inside <list>
        for node in arch.xpath('//field[@name][not(ancestor::list)]'):
            field_name = node.get('name')
            if not field_name or field_name in SKIP_READONLY_ORG:
                continue
            existing = node.get('readonly', '')
            if existing and existing not in ('0', 'False', 'false'):
                node.set('readonly', f"({existing}) or ({readonly_condition})")
            else:
                node.set('readonly', readonly_condition)

        # Inject tier2_state as invisible field
        if arch.find('.//field[@name="tier2_state"]') is None:
            sheet = arch.find('.//sheet')
            if sheet is not None:
                f = etree.Element('field')
                f.set('name', 'tier2_state')
                f.set('invisible', '1')
                sheet.insert(0, f)

        res['arch'] = etree.tostring(arch, encoding='unicode')
        return res