from odoo import api, fields, models
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
from odoo.exceptions import UserError
from odoo import _
from lxml import etree
import json



class CashPlan(models.Model):
    _name = 'cash.plan'
    _description = 'Cash Release Plan'
    _rec_name = 'name'

    name = fields.Char('Reference', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval','Pending Approval'),
        ('approved', 'Approved'),
        ('done', 'Done'),
        ('cancel', 'Cancelled'),
        ], 'Status', default='draft', index=True, required=True, readonly=True, copy=False)

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id,
    )

    date_from = fields.Date('Start Date')
    date_to = fields.Date('End Date')
    budget_id = fields.Many2one('budget.budget', string='Budget')

    cash_plan_ids = fields.One2many(
        'cash.plan.line',
        'cash_id',
        string='Cash Plan Lines'
    )
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    
    # validate_label = fields.Char(compute="_compute_tier_labels")
    # reject_label = fields.Char(compute="_compute_tier_labels")
    # forward_label = fields.Char(compute="_compute_tier_labels")
    # return_label = fields.Char(compute="_compute_tier_labels")
    #
    #
    #
    # def _compute_tier_labels(self):
    #     user = self.env.user
    #
    #     for record in self:
    #         reviews = record.review_ids.filtered(lambda r: r.reviewer_id == user)
    #
    #
    #         tier_def = reviews[:1].definition_id or record.review_ids[:1].definition_id
    #
    #
    #         if tier_def:
    #             record.validate_label = tier_def.validate_button_label or "Validate"
    #             record.reject_label = tier_def.reject_button_label or "Reject"
    #             record.forward_label = tier_def.forward_button_label or "Forward"
    #             record.return_label = tier_def.return_button_label or "Return"
    #         else:
    #             record.validate_label = "Validate"
    #             record.reject_label = "Reject"
    #             record.forward_label = "Forward"
    #             record.return_label = "Return"
    
    
    
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views--------")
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
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
            if not plan or plan not in company_allowed_plans:
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        tree_meta = res['views'].get('list')
        if tree_meta and tree_meta.get('arch'):
            try:
                tree_arch = etree.fromstring(tree_meta['arch'].encode('utf-8'))
            except Exception:
                return res

            company = self.env.company

            for btn in tree_arch.xpath("//header/button"):
                btn_name = btn.get("name")

                if btn_name == "action_payment_validate_tier":
                    if company.mass_validate_label:
                        btn.set("string", company.mass_validate_label)

                elif btn_name == "action_payment_reject_tier":
                    if company.mass_reject_label:
                        btn.set("string", company.mass_reject_label)

            tree_meta['arch'] = etree.tostring(tree_arch, encoding='unicode')

        return res

    @api.onchange('budget_id')
    def _onchange_budget_id(self):
        if self.budget_id:
            duplicate = self.env['cash.plan'].search([
                ('budget_id', '=', self.budget_id.id),
                ('id', '!=', self.id),
            ], limit=1)

            if duplicate:
                return {
                    'warning': {
                        'title': "Budget Already Used",
                        'message': f"This budget is already linked to another Cash Plan: {duplicate.name}."
                    }
                }

            self.date_from = self.budget_id.date_from
            self.date_to = self.budget_id.date_to
        else:
            self.date_from = False
            self.date_to = False

    # @api.model
    # def create(self, vals):
    #     if not vals.get('name'):
    #         vals['name'] = self.env['ir.sequence'].next_by_code('cash.plan.seq') or _('New')
    #     return super().create(vals)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code('cash.plan.seq') or 'New'

        return super().create(vals_list)


    def action_generate_cash_plan(self):
        for rec in self:
            rec.cash_plan_ids.unlink()

            if not rec.date_from or not rec.date_to:
                raise UserError("Please set Start Date and End Date on the budget.")

            frequency = rec.company_id.cash_plan_frequency or 'monthly'

            segment_ids = list(set(rec.budget_id.budget_distribution_ids.mapped('segment1.id')))
            if not segment_ids:
                raise UserError("No segments found in related Budget Distributions.")

            segments = self.env['account.analytic.account'].browse(segment_ids)

            if frequency == 'monthly':
                step = relativedelta(months=1)
            elif frequency == 'quarterly':
                step = relativedelta(months=3)
            else:
                step = relativedelta(weeks=1)

            cash_plan_vals = []
            for segment in segments:
                start_date = rec.date_from
                while start_date <= rec.date_to:
                    if frequency == 'monthly':
                        end_date = start_date + relativedelta(day=31)
                    else:
                        end_date = start_date + step - timedelta(days=1)

                    if end_date > rec.date_to:
                        end_date = rec.date_to

                    vals = {
                        'cash_id': rec.id,
                        'segment1': segment.id,
                        'start_date': start_date,
                        'end_date': end_date,
                        'approved_amount': 0.0,
                        'actual_cash': 0.0,
                    }
                    cash_plan_vals.append((0, 0, vals))

                    start_date = end_date + timedelta(days=1)

            rec.write({'cash_plan_ids': cash_plan_vals})

class CashPlanLine(models.Model):
    _name = 'cash.plan.line'
    _description = 'Cash Plan'

    budget_id = fields.Many2one('budget.budget', string='Budget', ondelete='cascade')
    cash_id = fields.Many2one('cash.plan', string='Cash Plan', ondelete='cascade')
    segment1 = fields.Many2one('account.analytic.account')
    start_date = fields.Date('Start Date')
    end_date = fields.Date('End Date')
    approved_amount = fields.Monetary(
        'Approved Amount (To be entered manually based on economic outlook)',
        currency_field='currency_id',
    )
    actual_cash = fields.Monetary(
        'Actual (Practical) Cash',
        compute='_compute_actual_cash',
        store=False,
        currency_field='currency_id',
    )

    available_cash = fields.Monetary(
        'Available Cash',
        compute='_compute_available_cash',
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id,
    )

    @api.depends(
        'cash_id', 'start_date', 'end_date',
        'segment1'
    )
    def _compute_actual_cash(self):
        """Compute Actual Cash from analytic items linked to bank/cash journals."""
        for rec in self:
            if not rec.start_date or not rec.end_date:
                rec.actual_cash = 0.0
                continue

            domain = [
                ('date', '>=', rec.start_date),
                ('date', '<=', rec.end_date),
                ('journal_id.type', 'in', ['bank', 'cash']),
            ]

            if rec.segment1:
                domain.append(('move_line_id.move_id.segment1', '=', rec.segment1.id))
            print("domain------------------",domain)
            analytic_lines = self.env['account.analytic.line'].search(domain)
            print("analytic_lines------------------",analytic_lines)
            rec.actual_cash = sum(l.amount for l in analytic_lines if l.amount > 0)

    @api.depends('approved_amount', 'actual_cash')
    def _compute_available_cash(self):
        for rec in self:
            rec.available_cash = (rec.approved_amount or 0.0) - (rec.actual_cash or 0.0)
            print("*******************************************************************",rec.available_cash)

    def action_view_entries(self):
        self.ensure_one()
        if not self.start_date or not self.end_date:
            raise UserError("Please make sure start and end dates are defined.")

        domain = [
            ('date', '>=', self.start_date),
            ('date', '<=', self.end_date),
            ('journal_id.type', 'in', ['bank', 'cash']),
            ('amount', '>', 0), 
        ]
        if self.segment1:
            domain.append(('move_line_id.move_id.segment1', '=', self.segment1.id))

        return {
            'type': 'ir.actions.act_window',
            'name': 'Cash Analytic Entries',
            'res_model': 'account.analytic.line',
            'view_mode': 'list,form',
            'domain': domain,
            'target': 'current',
        }