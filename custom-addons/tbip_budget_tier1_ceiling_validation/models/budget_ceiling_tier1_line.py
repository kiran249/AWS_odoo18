# ---------------------------------------------------------------------------
# budget_ceiling_tier1_line.py
#
# Inherits budget.ceiling.tier1.line to make all 9 detail form views
# (General/Central/Local x Current/FY+1/FY+2) fully readonly when the
# parent budget.ceiling.tier1 state is NOT 'draft'.
#
# Fix note:
#   Fields inside a <list> (One2many) are evaluated in the COMODEL context,
#   not the parent form context. So `tier1_state` is NOT available inside
#   <list> field nodes. The correct approach is:
#     - Apply readonly to the <list> tag itself (uses parent form context)
#     - Apply readonly to top-level <form> fields only (not inside lists)
#     - Never inject readonly on <field> nodes that are children of <list>
# ---------------------------------------------------------------------------

from lxml import etree
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Fields that should never have readonly injected
SKIP_READONLY_FIELDS = {
    'currency_id',
    'detail_type',
    'year_type',
    'budget_ceiling_type_id',
    'tier1_state',
}

# Buttons that mutate data — hidden when not draft
MUTATION_BUTTONS = {
    'action_load_data',
    'action_open_import_tier1_wizard',
}


class BudgetCeilingTier1Line(models.Model):
    _inherit = 'budget.ceiling.tier1.line'

    # ------------------------------------------------------------------ #
    #  Related field: exposes parent state inside this model's views       #
    # ------------------------------------------------------------------ #
    tier1_state = fields.Selection(
        related='tier1_id.state',
        string="Parent Tier1 State",
        store=False,
        readonly=True,
    )

    # ------------------------------------------------------------------ #
    #  Backend write/unlink block — true safety net                        #
    #  Prevents saves even if frontend readonly is bypassed                #
    # ------------------------------------------------------------------ #
    def _check_parent_state(self):
        for rec in self:
            if rec.tier1_id.state != 'draft':
                raise ValidationError(_(
                    "You cannot modify ceiling lines when the Budget Ceiling "
                    "is not in Draft state."
                ))

    def write(self, vals):
        self._check_parent_state()
        return super().write(vals)

    def unlink(self):
        self._check_parent_state()
        return super().unlink()

    # ------------------------------------------------------------------ #
    #  get_view override — patches arch at render time                     #
    # ------------------------------------------------------------------ #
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

        # ----------------------------------------------------------------
        # 1. Inject readonly on top-level <form> fields ONLY.
        #    We explicitly skip any <field> that is a descendant of <list>
        #    because inside a list, the evaluation context is the comodel
        #    record — tier1_state is NOT available there.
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
        # 2. Apply readonly to the <list> tag itself — this IS evaluated
        #    in the parent form context so tier1_state is accessible here.
        #    This locks the entire list: no inline editing, no row
        #    create/delete buttons shown.
        # ----------------------------------------------------------------
        for node in arch.xpath('//field[starts-with(@name,"detail_")]/list'):
            existing_ro = node.get('readonly', '')
            if existing_ro and existing_ro not in ('0', 'False', 'false'):
                node.set('readonly', f"({existing_ro}) or ({readonly_condition})")
            else:
                node.set('readonly', readonly_condition)

        # ----------------------------------------------------------------
        # 3. Hide data-mutation buttons when not draft.
        #    Export is intentionally kept visible (read-only action).
        # ----------------------------------------------------------------
        for node in arch.xpath('//button[@name]'):
            btn_name = node.get('name', '')
            if btn_name in MUTATION_BUTTONS:
                existing_inv = node.get('invisible', 'False')
                node.set(
                    'invisible',
                    f"({existing_inv}) or ({readonly_condition})"
                )

        # ----------------------------------------------------------------
        # 4. Ensure tier1_state is present as an invisible field so Odoo
        #    loads its value into the form record data.
        #    Must be at top-level inside <sheet>, NOT inside a <list>.
        # ----------------------------------------------------------------
        if arch.find('.//field[@name="tier1_state"]') is None:
            sheet = arch.find('.//sheet')
            if sheet is not None:
                state_field = etree.Element('field')
                state_field.set('name', 'tier1_state')
                state_field.set('invisible', '1')
                sheet.insert(0, state_field)

        res['arch'] = etree.tostring(arch, encoding='unicode')
        return res
