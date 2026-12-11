# -*- coding: utf-8 -*-
from odoo import models, fields, api
from .base_model_extension import _tbip_table_exists_cache


class TbipAccessRule(models.Model):
    """
    Single Access Management rule record.
    All restriction types live as tabs (One2many lines) on this form —
    matching the Terabits Simplify Access Management UX pattern.
    """
    _name = 'tbip.access.rule'
    _description = 'Access Management Role'
    _order = 'name'

    name = fields.Char(string='Role Name', required=True)
    active = fields.Boolean(default=True)

    # ── Who this rule applies to ──────────────────────────────────────────
    user_ids = fields.Many2many(
        'res.users', 'tbip_access_rule_user_rel',
        'rule_id', 'user_id', string='Users',
    )
    group_ids = fields.Many2many(
        'res.groups', 'tbip_access_rule_group_rel',
        'rule_id', 'group_id', string='Groups',
    )
    company_ids = fields.Many2many(
        'res.company', 'tbip_access_rule_company_rel',
        'rule_id', 'company_id', string='Companies',
    )

    # ── Per-user boolean flags (Global tab) ───────────────────────────────
    read_only = fields.Boolean(
        string='Read-Only',
        help='User can read everything but cannot create, edit or delete.',
    )
    disable_developer_mode = fields.Boolean(
        string='Disable Developer Mode',
        help='Prevent this user from activating debug mode.',
    )
    hide_import = fields.Boolean(string='Hide Import')
    hide_export = fields.Boolean(string='Hide Export')
    hide_duplicate = fields.Boolean(string='Hide Duplicate')
    hide_archive = fields.Boolean(string='Hide Archive/Unarchive')
    disable_login = fields.Boolean(
        string='Disable Login',
        help='Block this user from logging in.',
    )
    hide_create_m2o = fields.Boolean(
        string='Hide Create & Create/Edit (Many2one)',
    )

    # ── Tab: Hide Menu ────────────────────────────────────────────────────
    menu_line_ids = fields.One2many(
        'tbip.access.rule.menu', 'rule_id', string='Menus to Hide',
    )

    # ── Tab: Model Access ─────────────────────────────────────────────────
    model_line_ids = fields.One2many(
        'tbip.access.rule.model', 'rule_id', string='Model Access',
    )

    # ── Tab: Field Access ─────────────────────────────────────────────────
    field_line_ids = fields.One2many(
        'tbip.access.rule.field', 'rule_id', string='Field Access',
    )

    # ── Tab: Domain Access ────────────────────────────────────────────────
    domain_line_ids = fields.One2many(
        'tbip.access.rule.domain', 'rule_id', string='Domain Access',
    )

    # ── Tab: Button / Tab Access ──────────────────────────────────────────
    button_line_ids = fields.One2many(
        'tbip.access.rule.button', 'rule_id', string='Button Restrictions',
    )
    tab_line_ids = fields.One2many(
        'tbip.access.rule.tab', 'rule_id', string='Tab/Page Restrictions',
    )

    # ── Tab: Hide Reports ─────────────────────────────────────────────────
    report_line_ids = fields.One2many(
        'tbip.access.rule.report', 'rule_id', string='Reports to Hide',
    )

    # ── Tab: Hide Filter / Group By ───────────────────────────────────────
    filter_line_ids = fields.One2many(
        'tbip.access.rule.filter', 'rule_id', string='Filter/Group By',
    )

    # ── Tab: Chatter ──────────────────────────────────────────────────────
    hide_chatter = fields.Boolean(string='Hide Chatter')
    hide_send_message = fields.Boolean(string='Hide Send Message')
    hide_log_note = fields.Boolean(string='Hide Log Note')
    hide_activities = fields.Boolean(string='Hide Schedule Activity')

    notes = fields.Text(string='Notes')

    # ── Smart button counts ───────────────────────────────────────────────
    menu_count = fields.Integer(compute='_compute_counts')
    model_count = fields.Integer(compute='_compute_counts')
    field_count = fields.Integer(compute='_compute_counts')
    domain_count = fields.Integer(compute='_compute_counts')
    button_count = fields.Integer(compute='_compute_counts')

    @api.depends('menu_line_ids', 'model_line_ids', 'field_line_ids',
                 'domain_line_ids', 'button_line_ids')
    def _compute_counts(self):
        for rec in self:
            rec.menu_count = len(rec.menu_line_ids)
            rec.model_count = len(rec.model_line_ids)
            rec.field_count = len(rec.field_line_ids)
            rec.domain_count = len(rec.domain_line_ids)
            rec.button_count = len(rec.button_line_ids)

    # ── Cache invalidation ────────────────────────────────────────────────
    def _tbip_bust_cache(self):
        """Clear caches so rule changes take effect on next page load
        without requiring users to logout/login."""
        _tbip_table_exists_cache.clear()
        # Invalidate ir.ui.menu cache so menu hides apply immediately
        self.env['ir.ui.menu'].clear_caches()

    def write(self, vals):
        res = super().write(vals)
        self._tbip_bust_cache()
        return res

    def unlink(self):
        res = super().unlink()
        self._tbip_bust_cache()
        return res


# ── One2many line models ──────────────────────────────────────────────────────

class TbipAccessRuleMenu(models.Model):
    _name = 'tbip.access.rule.menu'
    _description = 'Menu Hide Rule Line'

    rule_id = fields.Many2one(
        'tbip.access.rule', string='Rule', ondelete='cascade', required=True,
    )
    menu_id = fields.Many2one(
        'ir.ui.menu', string='Menu', required=True, ondelete='cascade',
    )
    notes = fields.Char(string='Notes')


class TbipAccessRuleModel(models.Model):
    _name = 'tbip.access.rule.model'
    _description = 'Model Access Rule Line'

    rule_id = fields.Many2one(
        'tbip.access.rule', string='Rule', ondelete='cascade', required=True,
    )
    model_id = fields.Many2one(
        'ir.model', string='Model', required=True, ondelete='cascade',
    )
    allow_create = fields.Boolean(string='Create', default=True)
    allow_read = fields.Boolean(string='Read', default=True)
    allow_write = fields.Boolean(string='Write', default=True)
    allow_unlink = fields.Boolean(string='Delete', default=True)

    # ── UI-level model restrictions (enforced via session + JS) ───────────
    model_readonly       = fields.Boolean(string='Make Model Read-Only')
    hide_create          = fields.Boolean(string='Hide Create')
    hide_delete          = fields.Boolean(string='Hide Delete')
    hide_duplicate_model = fields.Boolean(string='Hide Duplicate')
    hide_archive_model   = fields.Boolean(string='Hide Archive/Unarchive')
    hide_export_model    = fields.Boolean(string='Hide Export')
    hide_import_model    = fields.Boolean(string='Hide Import')
    hide_chatter_model   = fields.Boolean(string='Hide Chatter')

    # ── Report hiding per model ────────────────────────────────────────────
    hide_report_ids = fields.Many2many(
        'ir.actions.report',
        'tbip_rule_model_report_rel',
        'line_id', 'report_id',
        string='Hide Reports',
        domain="[('binding_model_id', '=', model_id)]",
    )

    @api.onchange('model_id')
    def _onchange_model_id(self):
        self.hide_report_ids = [(5, 0, 0)]


class TbipAccessRuleField(models.Model):
    _name = 'tbip.access.rule.field'
    _description = 'Field Access Rule Line'

    rule_id = fields.Many2one(
        'tbip.access.rule', string='Rule', ondelete='cascade', required=True,
    )
    model_id = fields.Many2one(
        'ir.model', string='Model', required=True, ondelete='cascade',
    )
    field_id = fields.Many2one(
        'ir.model.fields', string='Field', required=True, ondelete='cascade',
        domain="[('model_id', '=', model_id)]",
    )
    restriction_type = fields.Selection([
        ('hide', 'Hide'),
        ('readonly', 'Read Only'),
        ('required', 'Required'),
    ], string='Restriction', required=True, default='readonly')
    condition_domain = fields.Char(
        string='Condition',
        help="Apply only when record matches this domain. "
             "Example: [('state','=','done')]",
    )

    @api.onchange('model_id')
    def _onchange_model_id(self):
        self.field_id = False


class TbipAccessRuleDomain(models.Model):
    _name = 'tbip.access.rule.domain'
    _description = 'Domain Access Rule Line'

    rule_id = fields.Many2one(
        'tbip.access.rule', string='Rule', ondelete='cascade', required=True,
    )
    model_id = fields.Many2one(
        'ir.model', string='Model', required=True, ondelete='cascade',
    )
    domain_expression = fields.Char(
        string='Domain', required=True,
        help="Example: [('user_id','=',uid)]",
    )
    # Domain is always enforced at _search level (hard security)


class TbipAccessRuleButton(models.Model):
    _name = 'tbip.access.rule.button'
    _description = 'Button Restriction Rule Line'

    rule_id = fields.Many2one(
        'tbip.access.rule', string='Rule', ondelete='cascade', required=True,
    )
    model_id = fields.Many2one(
        'ir.model', string='Model', required=True, ondelete='cascade',
    )
    # Dropdown — populated by scanning the model's views on onchange.
    button_catalog_id = fields.Many2one(
        'tbip.button.catalog',
        string='Button',
        domain="[('model_id', '=', model_id)]",
        ondelete='set null',
        help='Pick from buttons found in this model\'s views. '
             'Selecting one auto-fills the technical name below.',
    )
    button_name = fields.Char(
        string='Button Name',
        help='Technical name attribute. Example: action_confirm. '
             'Auto-filled from the dropdown, but can be typed manually '
             'as a fallback if the button is not in the catalog.',
    )
    button_string = fields.Char(
        string='Button Label',
        help='Visible label. Used if name not set.',
    )
    restriction_type = fields.Selection([
        ('hide', 'Hide'),
        ('readonly', 'Disabled'),
    ], string='Restriction', required=True, default='hide')
    condition_domain = fields.Char(
        string='Condition',
        help="Apply only when record matches this domain.",
    )

    @api.onchange('model_id')
    def _onchange_model_id_button(self):
        """Refresh the button catalog for the newly picked model and
        clear the current selection so the dropdown re-populates."""
        self.button_catalog_id = False
        self.button_name = False
        self.button_string = False
        if self.model_id:
            self.env['tbip.button.catalog']._rescan_model(self.model_id.id)

    @api.onchange('button_catalog_id')
    def _onchange_button_catalog_id(self):
        """Sync the technical name and label from the dropdown pick."""
        if self.button_catalog_id:
            self.button_name = self.button_catalog_id.name
            self.button_string = self.button_catalog_id.string or False


class TbipAccessRuleTab(models.Model):
    _name = 'tbip.access.rule.tab'
    _description = 'Tab/Page Restriction Rule Line'

    rule_id = fields.Many2one(
        'tbip.access.rule', string='Rule', ondelete='cascade', required=True,
    )
    model_id = fields.Many2one(
        'ir.model', string='Model', required=True, ondelete='cascade',
    )
    page_name = fields.Char(
        string='Page Name',
        help='name attribute of the notebook page.',
    )
    page_string = fields.Char(
        string='Page Label',
        help='Visible string of the tab.',
    )
    condition_domain = fields.Char(string='Condition')


class TbipAccessRuleFilter(models.Model):
    _name = 'tbip.access.rule.filter'
    _description = 'Filter/Group By Restriction Rule Line'

    rule_id = fields.Many2one(
        'tbip.access.rule', string='Rule', ondelete='cascade', required=True,
    )
    model_id = fields.Many2one(
        'ir.model', string='Model', required=True, ondelete='cascade',
    )
    # ── Catalog dropdowns (auto-populated on model_id onchange) ───────────
    filter_catalog_id = fields.Many2one(
        'tbip.filter.catalog',
        string='Filter',
        domain="[('model_id', '=', model_id), ('filter_type', '=', 'filter')]",
        ondelete='set null',
        help='Pick a filter from this model\'s search view.',
    )
    groupby_catalog_id = fields.Many2one(
        'tbip.filter.catalog',
        string='Group By',
        domain="[('model_id', '=', model_id), ('filter_type', '=', 'groupby')]",
        ondelete='set null',
        help='Pick a group-by from this model\'s search view.',
    )
    # Keep char fields as fallback for manual entry / backward compat
    filter_name = fields.Char(
        string='Filter Name',
        help='Auto-filled from Filter dropdown. Edit manually if not in catalog.',
    )
    group_by_name = fields.Char(
        string='Group By Name',
        help='Auto-filled from Group By dropdown. Edit manually if not in catalog.',
    )
    hide_search_panel = fields.Boolean(string='Hide Search Panel')

    @api.onchange('model_id')
    def _onchange_model_id_filter(self):
        self.filter_catalog_id = False
        self.groupby_catalog_id = False
        self.filter_name = False
        self.group_by_name = False
        if self.model_id:
            self.env['tbip.filter.catalog']._rescan_model(self.model_id.id)

    @api.onchange('filter_catalog_id')
    def _onchange_filter_catalog_id(self):
        if self.filter_catalog_id:
            self.filter_name = self.filter_catalog_id.name

    @api.onchange('groupby_catalog_id')
    def _onchange_groupby_catalog_id(self):
        if self.groupby_catalog_id:
            self.group_by_name = self.groupby_catalog_id.name


class TbipAccessRuleReport(models.Model):
    _name = 'tbip.access.rule.report'
    _description = 'Report Hide Rule Line'

    rule_id = fields.Many2one(
        'tbip.access.rule', string='Rule', ondelete='cascade', required=True,
    )
    # model_id must be selected FIRST — report_id domain depends on it
    model_id = fields.Many2one(
        'ir.model', string='Model', required=True, ondelete='cascade',
        help='Pick the model first; only reports bound to this model will appear.',
    )
    report_id = fields.Many2one(
        'ir.actions.report', string='Report', required=True, ondelete='cascade',
        domain="[('binding_model_id', '=', model_id)]",
    )
    notes = fields.Char(string='Notes')

    @api.onchange('model_id')
    def _onchange_model_id(self):
        self.report_id = False