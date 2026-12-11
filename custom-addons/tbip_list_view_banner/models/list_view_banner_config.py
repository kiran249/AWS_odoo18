# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.tools.safe_eval import safe_eval


class ListViewBannerConfig(models.Model):
    _name = 'list.view.banner.config'
    _description = 'List View Banner Configuration'
    _order = 'sequence, id'
    _inherit = ['mail.thread']

    name = fields.Char(string='Banner Name', required=True, translate=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)

    target_model_id = fields.Many2one('ir.model', string='Target Model', ondelete='cascade')
    target_model_ids = fields.Many2many('ir.model', string='Target Models', required=True)

    # ── Action / View restriction ───────────────────────────────────────
    # Two views of the SAME model (e.g. "Bill Processing" vs "Vendor Bills"
    # on account.move) each have their own window action. If they share the
    # same domain/context, the visibility_domain entailment check cannot tell
    # them apart. Binding the banner to a specific window action pins it to
    # exactly that view.
    #   empty      → show on every view/action of the target model (as before)
    #   [actions]  → show ONLY when the list is opened from one of these actions
    restrict_action_ids = fields.Many2many(
        'ir.actions.act_window',
        'list_view_banner_config_action_rel',
        'config_id', 'action_id',
        string='Restrict to Actions',
        help=(
            'If set, this banner appears only when the list is opened from one '
            'of these window actions (e.g. "Bill Processing").\n'
            'Leave empty to show on every view of the target model(s), '
            'subject to the visibility domain.'
        ),
    )

    target_model_name = fields.Char(
        related='target_model_id.model',
        string='Model Technical Name',
        store=False, readonly=True,
    )

    # ── Visibility Domain ─────────────────────────────────────
    # Evaluated against the action context sent by JS.
    # The domain widget shows real field names (e.g. move_type).
    # JS also sends move_type = default_move_type so field-name
    # domains work directly.
    #
    # Examples:
    #   [("move_type","=","in_invoice")]  → Vendor Bills only
    #   [("move_type","=","out_invoice")] → Customer Invoices only
    #   [("move_type","=","entry")]       → Journal Entries only
    #   []                                → all views of the model
    visibility_domain = fields.Char(
        string='Visibility Domain',
        default='[]',
        help=(
            'Restrict which view of the target model shows this banner.\n'
            'Evaluated against the action context.\n\n'
            'Examples (for account.move):\n'
            '  [("move_type","=","in_invoice")]  → Vendor Bills only\n'
            '  [("move_type","=","out_invoice")] → Customer Invoices only\n'
            '  [("move_type","=","entry")]        → Journal Entries only\n'
            '  []  → show on all views of the target model'
        )
    )

    # Computed model name for domain widget (uses first of target_model_ids)
    visibility_domain_model_name = fields.Char(
        compute='_compute_visibility_domain_model_name',
        store=False,
    )

    @api.depends('target_model_ids')
    def _compute_visibility_domain_model_name(self):
        for rec in self:
            rec.visibility_domain_model_name = (
                rec.target_model_ids[:1].model if rec.target_model_ids else False
            )

    # ── Per-model domain lines (one row per target model) ─────────────────
    model_line_ids = fields.One2many(
        'list.view.banner.model.line',
        'banner_config_id',
        string='Model Domain Rules',
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            rec._sync_model_lines()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'target_model_ids' in vals:
            for rec in self:
                rec._sync_model_lines()
        return res

    def _sync_model_lines(self):
        """Keep model_line_ids in sync with target_model_ids."""
        existing = {line.model_id.id: line for line in self.model_line_ids}
        current_ids = set(self.target_model_ids.ids)

        # Remove lines whose model was de-selected
        for model_id, line in list(existing.items()):
            if model_id not in current_ids:
                line.unlink()

        # Add lines for newly added models
        for model_id in current_ids:
            if model_id not in existing:
                self.env['list.view.banner.model.line'].create({
                    'banner_config_id': self.id,
                    'model_id': model_id,
                    'visibility_domain': '[]',
                })

    # ── View-type scope ─────────────────────────────────────────────────
    # Restrict a banner to one view type of the action. Combine with
    # restrict_action_ids to show DIFFERENT banners on the list and kanban
    # views of the SAME action (e.g. Bill Processing list vs kanban).
    #   all    → show on both list and kanban (default, = current behaviour)
    #   list   → only the list view
    #   kanban → only the kanban view
    view_type_scope = fields.Selection([
        ('all', 'All Views'),
        ('list', 'List View Only'),
        ('kanban', 'Kanban View Only'),
    ], string='Show On View', default='all',
        help=(
            'Restrict this banner to a specific view type of the action.\n'
            'Combine with "Restrict to Actions" to show different banners on '
            'the list and kanban views of the SAME action.'
        ))

    banner_style = fields.Selection([
        ('solid', 'Solid'),
        ('minimal', 'Minimal / Outline'),
    ], string='Banner Style', default='solid', required=True)

    primary_color = fields.Char(string='Primary Color', default='#3273F3')
    secondary_color = fields.Char(string='Secondary Color', default='#C4E0F9')
    banner_title = fields.Char(string='Banner Title', translate=True)
    banner_subtitle = fields.Char(string='Banner Subtitle', translate=True)
    show_icon = fields.Boolean(string='Show Decorative Icon', default=False)
    banner_icon = fields.Char(string='Banner Icon (FA)', default='fa-th-large')

    button_ids = fields.One2many(
        'list.view.banner.button', 'banner_config_id',
        string='Shortcut Buttons', context={'active_test': False}
    )
    button_count = fields.Integer(compute='_compute_button_count')
    group_ids = fields.Many2many('res.groups', string='Visible to Groups')
    banner_image = fields.Binary(string='Banner Background Image', attachment=True)
    banner_image_filename = fields.Char()
    fiscal_year_id = fields.Many2one('account.fiscal.year', string='Fiscal Year', ondelete='cascade')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
    ], string='Status', default='draft')

    @api.depends('button_ids')
    def _compute_button_count(self):
        for rec in self:
            rec.button_count = len(rec.button_ids)

    def get_banner_data(self):
        self.ensure_one()
        return {
            'id': self.id,
            'name': self.name,
            'banner_style': self.banner_style,
            'primary_color': self.primary_color,
            'secondary_color': self.secondary_color,
            'banner_title': self.banner_title or '',
            'banner_subtitle': self.banner_subtitle or '',
            'show_icon': self.show_icon,
            'banner_icon': self.banner_icon or 'fa-th-large',
            'target_models': [{'model': m.model, 'name': m.name} for m in self.target_model_ids],
            'buttons': self.button_ids.sorted('sequence').get_button_data_list(),
            'banner_image': (
                f"/web/image/list.view.banner.config/{self.id}/banner_image"
                if self.banner_image else False
            ),
        }

    def action_open_buttons(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Buttons — %s' % self.name,
            'res_model': 'list.view.banner.button',
            'view_mode': 'list,form',
            'domain': [('banner_config_id', '=', self.id)],
            'context': {'default_banner_config_id': self.id},
            'target': 'current',
        }

    @api.model
    def get_banner_for_model(self, model_name, action_domain=None, action_id=None, view_type=None):
        """
        Called by JS. Filters banners by:
          1. target_model_ids contains model_name
          2. group access
          3. restrict_action_ids — if set, the CURRENT window action id
             (sent by JS as action_id) must be in the list. This pins a
             banner to one specific view of a model that has several views.
          4. visibility_domain — two-phase evaluation:
               Phase 1: leaves whose key exists in action context → context check
               Phase 2: leaves whose key is NOT in action context → ORM search_count
                        on the target model (so model-field domains like
                        supplier_rank work on any model without action context keys)

        The JS passes context via kwargs which becomes self.env.context.
        It includes both default_move_type AND move_type (mirrored) so
        domain rules using either key work correctly.
        """
        env_groups = self.env.user.groups_id.ids
        action_ctx = dict(self.env.context)

        # Mirror default_X → X so domain widget field names work
        # e.g. default_move_type → move_type
        for key in list(action_ctx.keys()):
            if key.startswith('default_'):
                field_key = key[len('default_'):]
                if field_key not in action_ctx:
                    action_ctx[field_key] = action_ctx[key]

        banners = self.search([
            ('target_model_ids.model', 'in', [model_name]),
            ('active', '=', True),
        ], order='sequence asc')

        result = []
        for banner in banners:
            # Group check
            if banner.group_ids and not any(
                g in env_groups for g in banner.group_ids.ids
            ):
                continue

            # Action / view restriction — pin banner to a specific window
            # action when configured. Without a matching action id, skip.
            if banner.restrict_action_ids and (
                not action_id or action_id not in banner.restrict_action_ids.ids
            ):
                continue

            # View-type scope — hide the banner on the view types it isn't
            # meant for. Null / 'all' → show everywhere (backward compatible).
            scope = banner.view_type_scope or 'all'
            if scope != 'all' and view_type and view_type != scope:
                continue

            # Per-model visibility domain check (two-phase)
            # Look up the domain line for this specific model
            model_line = banner.model_line_ids.filtered(
                lambda l: l.model_name == model_name
            )
            vis = (
                model_line[0].visibility_domain if model_line
                else (banner.visibility_domain or '[]')
            ).strip()
            if vis and vis != '[]':
                try:
                    vis_domain = safe_eval(vis)
                    if vis_domain and not _domain_matches(
                        vis_domain, action_ctx, model_name, self.env,
                        action_domain=action_domain
                    ):
                        continue
                except Exception:
                    pass  # invalid domain → show banner

            result.append(banner.get_banner_data())

        return result


def _domain_matches(domain, ctx, model_name, env, action_domain=None):
    """
    Two-phase visibility domain evaluation:

    For each leaf in the domain:
      - If the field key exists in action context → compare against context value
        (fast, no DB hit — used for move_type, journal_type, etc.)
      - If the field key is NOT in action context → the leaf is checked against
        the current action's own domain using an ENTAILMENT test (see below),
        not a plain existence test.

    Why entailment, not existence:
    A naive "does at least one matching record exist in this action's domain"
    check can't tell a view that is EXCLUSIVELY in that state apart from a
    broader view that merely CONTAINS some records in that state. Example:
    "Bills" both contain the same 3 approved bills,
    so an existence check matches both — the banner leaked onto "Bills".

    Entailment asks instead: does the action's own domain already guarantee
    every visible record satisfies the rule? That's true exactly when adding
    the rule as an extra filter removes nothing:

        count(action_domain) == count(action_domain + rule_leaves)

    On "Bill Processing" both sides are 3 (already scoped) → matches.
    On "Bills" the counts are 53 vs 3 → doesn't match → banner correctly
    hidden, even though some approved bills exist inside that broader view.

    All leaves are ANDed. '&', '|', '!' operator nodes are skipped
    (treated as AND, same as before).
    """
    ctx_leaves = []
    orm_leaves = []

    for leaf in domain:
        if not isinstance(leaf, (list, tuple)) or len(leaf) != 3:
            continue
        key, op, val = leaf
        if key in ctx:
            ctx_leaves.append((key, op, val))
        else:
            orm_leaves.append((key, op, val))

    # Phase 1 — context check
    for key, op, val in ctx_leaves:
        ctx_val = ctx.get(key)
        try:
            match op:
                case '=':
                    if ctx_val != val: return False
                case '!=':
                    if ctx_val == val: return False
                case 'in':
                    if ctx_val not in val: return False
                case 'not in':
                    if ctx_val in val: return False
                case '<':
                    if not (ctx_val < val): return False
                case '>':
                    if not (ctx_val > val): return False
                case '<=':
                    if not (ctx_val <= val): return False
                case '>=':
                    if not (ctx_val >= val): return False
        except Exception:
            return False

    # Phase 2 — entailment check for keys not in action context.
    # Does the action's own domain already guarantee these leaves for every
    # record it shows? If restricting further with the leaves doesn't
    # shrink the count, every visible record already satisfies them.
    if orm_leaves:
        try:
            Model = env[model_name].sudo()
            base = list(action_domain) if action_domain else []
            base_count = Model.search_count(base)
            restricted_count = Model.search_count(base + orm_leaves)
            if base_count != restricted_count:
                return False
        except Exception:
            return False

    return True