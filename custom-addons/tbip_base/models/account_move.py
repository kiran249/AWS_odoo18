from odoo import api, fields, models, _
from odoo.exceptions import UserError
from lxml import etree
from odoo.tools import cache
import json
from odoo.tools.safe_eval import safe_eval



class AccountMove(models.Model):
    _inherit = "account.move"
    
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
        
        return res
    
    
    def _check_required_product(self):
        for move in self:
            if move.move_type not in ("out_invoice","in_invoice","out_refund","in_refund"):
                continue
            
            for line in move.invoice_line_ids:
                if line.display_type in ('line_section', 'line_note'):
                    continue
                
                if not line.product_id:
                    raise UserError("Product is required on all invoice lines.")
    
    
    def write(self, vals):
        res = super().write(vals)
        if any(k.startswith('segment') for k in vals.keys()):
            self.mapped('line_ids')._compute_analytic_distribution()
        self._check_required_product()
        return res
    
    def create(self, vals_list):
        moves = super().create(vals_list)
        for move in moves:
            if any(f"segment{i}" in move for i in range(1, 11)):
                move.mapped('line_ids')._compute_analytic_distribution()
            move._check_required_product()
        return moves
    
    
    def _get_move_display_name(self, show_ref=False):
        base_name = super()._get_move_display_name(show_ref=show_ref)

        for move in self:
            
            if move.move_type == 'out_invoice':  
                date_value = move.invoice_date
            else:
                date_value = move.date

            date_str = date_value.strftime('%d-%m-%Y') if date_value else ''
            partner_name = move.partner_id.name or ''
            currency = move.currency_id or move.company_currency_id
            total_str = f"{currency.symbol or ''}{move.amount_total:,.2f}" if move.amount_total else ''

            
            parts = [p for p in [partner_name, date_str, total_str] if p]
            info = ', '.join(parts)

            
            if move.state == 'draft':
                if move.move_type == 'in_invoice':
                    name = f"Draft Bill ({info})" if info else "Draft Bill"
                elif move.move_type == 'out_invoice':
                    name = f"Draft Invoice ({info})" if info else "Draft Invoice"
                elif move.move_type == 'entry':
                    name = f"Draft Entry ({info})" if info else "Draft Entry"
                else:
                    name = base_name
            else:

                name = f"{base_name} ({info})" if info else base_name

            return name
        