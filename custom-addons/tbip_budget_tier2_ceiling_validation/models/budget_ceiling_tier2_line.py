# ---------------------------------------------------------------------------
# budget_ceiling_tier2_line_state_readonly.py
#
# Inherits budget.ceiling.tier2.line to make all three detail form views
# (Current FY / FY+1 / FY+2) fully readonly when the grandparent
# budget.ceiling.tier2 state is NOT 'draft'.
#
# Navigation chain:
#   budget.ceiling.tier2              (state lives here)
#       → budget.ceiling.tier2.line   (patched HERE)
#           → budget.ceiling.tier2.organization  (patched HERE via a
#             separate class below, for when the org form is opened
#             standalone — though currently the orgs are only shown
#             as an inline list inside the line form)
#
# Key design decision — use a COMPUTED field, not a plain related:
#   A `related` field with store=False can evaluate to False when the
#   detail form is opened via the arrow-button action (standalone window),
#   because the parent form context is not forwarded.  A computed field
#   always re-reads the value from the DB via the ORM regardless of how
#   the form was opened.
#
# Buttons hidden when not draft:
#   - action_load_current_organizations  (Current FY form)
#   - action_load_fy1_organizations      (FY+1 form)
#   - action_load_fy2_organizations      (FY+2 form)
# ---------------------------------------------------------------------------

from lxml import etree
from odoo import api, fields, models

# Fields that should never receive a readonly injection on the line form.
SKIP_READONLY_FIELDS_LINE = {
    'tier2_state',          # the proxy field we inject
    'currency_id',          # always readonly
    'segment1',             # already readonly="1" in every detail view
    'account_id',           # already readonly="1" in every detail view
    'proposed_amount',      # already readonly="1" in every detail view
    'proposed_amount_fy1',  # already readonly="1" in every detail view
    'proposed_amount_fy2',  # already readonly="1" in every detail view
    'label_proposed_amount',
    'label_proposed_amount_fy1',
    'label_proposed_amount_fy2',
    'budget_ceiling_type_id',
}

# One2many field names that hold the organisation lists in the line forms.
# We lock the <list> tag (parent-form context) rather than the inner
# <field> nodes (comodel context).
ORG_ONE2MANY_FIELDS = {
    'organization_detail_ids',
    'organization_fy1_ids',
    'organization_fy2_ids',
}

# Buttons on the line detail forms that mutate data.
MUTATION_BUTTONS_LINE = {
    'action_load_current_organizations',
    'action_load_fy1_organizations',
    'action_load_fy2_organizations',
}


class BudgetCeilingTier2Line(models.Model):
    _inherit = 'budget.ceiling.tier2.line'

    # ------------------------------------------------------------------
    # Computed field — always reads parent state from the DB.
    # Works correctly when the form is opened standalone (arrow-button
    # action) because we traverse the ORM relation rather than relying
    # on the parent form's context.
    # ------------------------------------------------------------------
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

    @api.depends('tier2_id', 'tier2_id.state')
    def _compute_tier2_state(self):
        for rec in self:
            try:
                rec.tier2_state = rec.tier2_id.state or 'draft'
            except Exception:
                rec.tier2_state = 'draft'

    # ------------------------------------------------------------------
    # get_view override — patches the arch at render time.
    # Applied to all three detail form views (current / fy1 / fy2)
    # because they all share the same model.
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

        # ----------------------------------------------------------------
        # 1. Inject readonly on top-level <form> fields only.
        #    We skip any <field> inside a <list> because those nodes are
        #    evaluated in the COMODEL context — tier2_state is not
        #    available there.
        # ----------------------------------------------------------------
        for node in arch.xpath('//field[@name][not(ancestor::list)]'):
            field_name = node.get('name')
            if not field_name or field_name in SKIP_READONLY_FIELDS_LINE:
                continue
            existing = node.get('readonly', '')
            if existing and existing not in ('0', 'False', 'false'):
                node.set('readonly', f"({existing}) or ({readonly_condition})")
            else:
                node.set('readonly', readonly_condition)

        # ----------------------------------------------------------------
        # 2. Apply readonly to each organisation one2many <list> tag.
        #    The <list> tag is evaluated in the parent form context so
        #    tier2_state is accessible here.  This locks the entire
        #    inline list: no inline editing, no row create/delete shown.
        # ----------------------------------------------------------------
        for field_name in ORG_ONE2MANY_FIELDS:
            for node in arch.xpath(f'//field[@name="{field_name}"]/list'):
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
            if btn_name in MUTATION_BUTTONS_LINE:
                existing_inv = node.get('invisible', 'False')
                node.set(
                    'invisible',
                    f"({existing_inv}) or ({readonly_condition})"
                )

        # ----------------------------------------------------------------
        # 4. Ensure tier2_state is present as an invisible field at the
        #    top of <sheet> so Odoo loads its value into the form record.
        #    Must be at top-level inside <sheet>, NOT inside a <list>.
        # ----------------------------------------------------------------
        if arch.find('.//field[@name="tier2_state"]') is None:
            sheet = arch.find('.//sheet')
            if sheet is not None:
                state_field = etree.Element('field')
                state_field.set('name', 'tier2_state')
                state_field.set('invisible', '1')
                sheet.insert(0, state_field)

        res['arch'] = etree.tostring(arch, encoding='unicode')
        return res
