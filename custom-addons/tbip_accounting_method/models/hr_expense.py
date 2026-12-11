from odoo import api, fields, models, _
from odoo.exceptions import UserError
from lxml import etree
import json




class HrExpenseSheet(models.Model):
    _inherit = "hr.expense.sheet"
    
    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')
    
    
    
    @api.model
    def default_get(self, fields_list):
        """Set default segment values from current user."""
        res = super().default_get(fields_list)
        user = self.env.user

        for i in range(1, 11):
            segment_field = f'segment{i}'
            user_default = getattr(user, f'segment{i}_id', False)
            if segment_field in fields_list and user_default:
                res[segment_field] = user_default.id
        return res
    
    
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

        return res
    
    
    
    def _prepare_bills_vals(self):
        vals = super()._prepare_bills_vals()
        
        for i in range(1, 11):
            field = f"segment{i}"
            if hasattr(self, field):
                vals[field] = getattr(self, field).id

        return vals
    
    
    def action_sheet_move_post(self):
        return super(
            HrExpenseSheet,
            self.with_context(expense_posting_skip_validation=True)
        ).action_sheet_move_post()
        
    
    
    
    
class HrExpense(models.Model):
    _inherit = 'hr.expense'



    def _prepare_payments_vals(self):
        vals = super()._prepare_payments_vals()

        sheet = self.sheet_id
        for i in range(1, 10+1):
            field = f"segment{i}"
            if hasattr(sheet, field):
                vals[field] = getattr(sheet, field).id

        return vals