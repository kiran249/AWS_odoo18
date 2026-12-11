import json
from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from markupsafe import Markup
from odoo import api, fields, models, _
from datetime import timedelta

class BudgetInstructions(models.Model):
    _name = 'budget.instructions'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _description = 'Budget Instructions'
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )
    instruction_line_ids = fields.One2many(
        'budget.instructions.line',
        'instructions_id',
        string='Instruction Lines',
    )

    state = fields.Selection([('draft', 'Draft'),
                               ('pending_approval', 'Pending Approval'),
                               ('approved', 'Approved')
                               ], default='draft', tracking=True)

    instruction_revenue_line_ids = fields.One2many(
        'budget.instructions.line',
        'instructions_id',
        domain=[('budget_type', '=', 'revenue')],
        string='Revenue Lines',
    )
    instruction_expenditure_line_ids = fields.One2many(
        'budget.instructions.line',
        'instructions_id',
        domain=[('budget_type', '=', 'expenditure')],
        string='Expenditure Lines',
    )

    instruction_advance_line_ids = fields.One2many(
        'budget.instructions.advance.line',
        'instructions_id',
        string='Advance Budget Lines',
    )

    active = fields.Boolean(string="Active", default=True)

    completion_due_date = fields.Date(
        string='Completion Due Date',
    )

    @api.constrains('fiscal_year_id', 'company_id', 'active')
    def _check_unique_fiscal_year(self):
        for rec in self:
            if not rec.active or not rec.fiscal_year_id:
                continue
            duplicate = self.sudo().search([
                ('id', '!=', rec.id),
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                ('company_id', '=', rec.company_id.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    "Budget Instructions (%(ref)s) already exist for fiscal year "
                    "%(fy)s. Only one Budget Instructions record is allowed per "
                    "fiscal year.",
                    ref=duplicate.name,
                    fy=rec.fiscal_year_id.display_name,
                ))

    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_id_duplicate(self):
        if not self.fiscal_year_id:
            return
        domain = [
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('company_id', '=', (self.company_id or self.env.company).id),
        ]
        if self._origin.id:
            domain.append(('id', '!=', self._origin.id))
        duplicate = self.sudo().search(domain, limit=1)
        if duplicate:
            raise ValidationError(_(
                    "Budget Instructions (%(ref)s) already exist for fiscal year "
                    "%(fy)s. Only one Budget Instructions record is allowed per "
                    "fiscal year.",
                    ref=duplicate.name,
                    fy=self.fiscal_year_id.display_name,
                ))


    @api.constrains('completion_due_date')
    def _check_completion_due_date(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.completion_due_date and rec.completion_due_date < today:
                raise ValidationError(_(
                    "Completion Due Date must be today or a future date."
                ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == _('New'):
                seq = self.env['ir.sequence'].next_by_code('budget.instructions')
                vals['name'] = seq or _('New')
        return super().create(vals_list)

    def action_fetch_from_approved_budget(self):
        self.ensure_one()

        approved = self.env['approved.budget'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('state', '=', 'approved'),
            ('active', '=', True),
        ], limit=1)

        if not approved:
            raise ValidationError(_(
                "No approved budget found in 'Approved' state for fiscal year %s."
            ) % self.fiscal_year_id.name)

        segment_fields = [f'segment{i}' for i in range(1, 11)]

        (
                self.instruction_revenue_line_ids
                | self.instruction_expenditure_line_ids
        ).unlink()

        revenue_vals = []
        for line in approved.approved_budget_revenue_line_ids:
            vals = {
                'instructions_id': self.id,
                'budget_type': 'revenue',
                'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                'account_id': line.account_id.id if line.account_id else False,
                'planned_amount': line.planned_amount or 0.0,
                'approved_amount': line.approved_amount or 0.0,
                'budget_percentage': line.budget_percentage or 0.0,
                'reason_html': line.reason_html or (line.summary_line_id.reason_html if line.summary_line_id else False),

            }
            for f in segment_fields:
                seg = line[f]
                vals[f] = seg.id if seg else False
            revenue_vals.append(vals)

        expenditure_vals = []
        for line in approved.approved_budget_expenditure_line_ids:
            vals = {
                'instructions_id': self.id,
                'budget_type': 'expenditure',
                'budget_ceiling_type_id': line.budget_ceiling_type_id.id,
                'account_id': line.account_id.id if line.account_id else False,
                'planned_amount': line.planned_amount or 0.0,
                'approved_amount': line.approved_amount or 0.0,
                'budget_percentage': line.budget_percentage or 0.0,
                'reason_html': line.reason_html or (line.summary_line_id.reason_html if line.summary_line_id else False),
            }
            for f in segment_fields:
                seg = line[f]
                vals[f] = seg.id if seg else False
            expenditure_vals.append(vals)

        if revenue_vals:
            self.env['budget.instructions.line'].create(revenue_vals)
        if expenditure_vals:
            self.env['budget.instructions.line'].create(expenditure_vals)

        self.action_fetch_advance_budget()


    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        form_meta = res['views'].get('form')
        if not form_meta:
            return res
        arch_str = form_meta.get('arch')
        if not arch_str:
            return res
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res

        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user

        for node in arch.xpath("//field"):
            field_name = node.get('name')
            if not field_name or not field_name.startswith('segment'):
                continue
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', field_name)], limit=1,
            )
            if not plan or plan not in company_allowed_plans:
                node.set('column_invisible', '1')
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['column_invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue
            node.set('string', plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(
                user, allowed_field, self.env['account.analytic.account'],
            )
            allowed_ids = allowed_values.ids
            if allowed_ids:
                node.set(
                    'domain',
                    f"[('id','child_of',{allowed_ids}),"
                    f"('block_entries','=',False)]",
                )
            else:
                node.set(
                    'domain',
                    f"[('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]",
                )

        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

    def action_fetch_advance_budget(self):
        self.ensure_one()

        advance_records = self.env['advance.budget'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
        ]).filtered(lambda r: r.validated)

        if not advance_records:
            raise ValidationError(_(
                "No validated advance budget found for fiscal year %s."
            ) % self.fiscal_year_id.name)

        self.instruction_advance_line_ids.unlink()

        advance_vals = []
        for ab in advance_records:
            for line in ab.advance_budget_line_ids:
                advance_vals.append({
                    'instructions_id': self.id,
                    'advance_budget_id': ab.id,
                    'segment1': line.segment1.id if line.segment1 else False,
                    'budget_ceiling_type_id': line.budget_ceiling_type_id.id if line.budget_ceiling_type_id else False,
                    'account_id': line.account_id.id if line.account_id else False,
                    'advance_amount': line.advance_amount or 0.0,
                    'advance_balance': line.balance or 0.0,
                })

        if advance_vals:
            self.env['budget.instructions.advance.line'].create(advance_vals)

    
    def action_notify_ordinators(self):
        """Send email + Discuss inbox notification to each ordinator."""
        self.ensure_one()

        if not self.completion_due_date:
            raise ValidationError(_(
                "Please set the Completion Due Date before notifying ordinators."
            ))
        if self.completion_due_date < fields.Date.context_today(self) + timedelta(days=15):
            raise ValidationError(_(
                "Completion Due Date must be at least 15 days from today."
            ))

        lines = (
                self.instruction_revenue_line_ids
                | self.instruction_expenditure_line_ids
        )

        users = self.env['res.users']
        for line in lines:
            if line.segment1 and line.segment1.ordinator_id:
                users |= line.segment1.ordinator_id

        if not users:
            raise ValidationError(_(
                "No ordinators found on the Segment 1 organisations of these instruction lines."
            ))

        template = self.env.ref(
            'tbip_budget_instructions.mail_template_budget_instructions_ordinator',
            raise_if_not_found=False,
        )

        partners = users.mapped('partner_id')
        due_date_str = self.completion_due_date.strftime('%d/%m/%Y')

        if template:
            for user in users.filtered(lambda u: u.partner_id):
                template.sudo().with_context(
                    completion_due_date=due_date_str,
                ).send_mail(
                    self.id,
                    force_send=True,
                    email_values={
                        'recipient_ids': [(4, user.partner_id.id)],
                        'email_to': False,
                    },
                )

        message = self.sudo().message_post(
            subject=_("Approved Budget Instructions: %s") % self.name,
            body=Markup(_(
                "The budget instructions <b>%s</b> for fiscal year <b>%s</b> "
                "have been approved. Please review your allocations and "
                "complete them by <b>%s</b>."
            )) % (
                     self.name,
                     self.fiscal_year_id.name,
                     due_date_str,
                 ),
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )

        existing = message.notification_ids.mapped('res_partner_id')
        missing = partners - existing

        if missing:
            self.env['mail.notification'].sudo().create([
                {
                    'mail_message_id': message.id,
                    'res_partner_id': partner.id,
                    'notification_type': 'inbox',
                    'notification_status': 'ready',
                }
                for partner in missing
            ])

        # Log entry: who was notified (internal note, visible in the chatter log)
        self.sudo().message_post(
            body=_("Notification sent to: %s.") % ', '.join(users.mapped('name')),
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Notifications Sent"),
                'message': _("Notified %s ordinator(s).") % len(users),
                'type': 'success',
                'sticky': False,
            },
        }

class BudgetInstructionsLine(models.Model):
    _name = 'budget.instructions.line'
    _description = 'Budget Instructions Line'

    instructions_id = fields.Many2one(
        'budget.instructions',
        string='Budget Instructions',
        ondelete='cascade',
        required=True,
    )
    company_id = fields.Many2one(
        related='instructions_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='instructions_id.currency_id',
        store=True,
        readonly=True,
    )

    budget_type = fields.Selection(
        [
            ('revenue', 'Revenue'),
            ('expenditure', 'Expenditure'),
        ],
        string='Budget Type',
        required=True,
    )

    segment1 = fields.Many2one('account.analytic.account', string='Segment 1')
    budget_ceiling_type_id = fields.Many2one('budget.ceiling.type', string='Ceiling Type')
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10')

    account_id = fields.Many2one(
        'account.account',
        string='Account',
        context={'show_parent_account': True},
    )
    planned_amount = fields.Monetary(
        string='Planned Amount',
        currency_field='currency_id',
    )
    approved_amount = fields.Monetary(
        string='Approved Budget',
        currency_field='currency_id',
        store=True,
        readonly=False,
    )
    budget_percentage = fields.Float(
        string='Budget Percentage',
        default=0.0,
    )

    reason_html = fields.Html(string='Remarks',store=True)


    def action_open_reason_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Remarks'),
            'res_model': 'budget.instructions.line.reason.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_line_id': self.id,
                'default_reason_html': self.reason_html,  # must match field name exactly
                'default_readonly_mode': True,
            },
        }


class BudgetInstructionsAdvanceLine(models.Model):
    _name = 'budget.instructions.advance.line'
    _description = 'Budget Instructions Advance Line'

    instructions_id = fields.Many2one(
        'budget.instructions',
        string='Budget Instructions',
        ondelete='cascade',
        required=True,
    )
    company_id = fields.Many2one(
        related='instructions_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related='instructions_id.currency_id',
        store=True,
        readonly=True,
    )
    advance_budget_id = fields.Many2one(
        'advance.budget',
        string='Advance Budget',
        ondelete='set null',
        readonly=True,
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string='Organization',
        readonly=True,
    )
    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string='Ceiling Type',
        readonly=True,
    )
    account_id = fields.Many2one(
        'account.account',
        string='Account',
        context={'show_parent_account': True},
        readonly=True,
    )
    advance_amount = fields.Monetary(
        string='Advance Amount',
        currency_field='currency_id',
        readonly=True,
    )
    advance_balance = fields.Monetary(
        string='Balance',
        currency_field='currency_id',
        readonly=True,
    )
