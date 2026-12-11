from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
from lxml import etree
import json
from odoo.osv import expression
import logging
from ast import literal_eval
_logger = logging.getLogger(__name__)


class AccountPayment(models.Model):
    _inherit = "account.payment"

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
    
   
    
    def _generate_journal_entry(self, write_off_line_vals=None, force_balance=None, line_ids=None):
        """Call super and add segment + voucher_type fields to the move header."""
        super()._generate_journal_entry(
            write_off_line_vals=write_off_line_vals,
            force_balance=force_balance,
            line_ids=line_ids,
        )

        for pay in self.filtered('move_id'):
            pay.move_id.write({
                'segment1': pay.segment1.id,
                'segment2': pay.segment2.id,
                'segment3': pay.segment3.id,
                'segment4': pay.segment4.id,
                'segment5': pay.segment5.id,
                'segment6': pay.segment6.id,
                'segment7': pay.segment7.id,
                'segment8': pay.segment8.id,
                'segment9': pay.segment9.id,
                'segment10': pay.segment10.id,
            })


    
    @api.model
    def default_get(self, fields_list):
        """Set default segment values from current user only for manual payments."""
        res = super().default_get(fields_list)
        user = self.env.user   
        if not self._context.get('from_payment_wizard'):
            print("-----------------------------------default_get")
            for i in range(1, 11):
                seg_field = f'segment{i}'
                user_default = getattr(user, f'{seg_field}_id', False)
                if seg_field in fields_list and user_default:
                    res[seg_field] = user_default.id
    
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
    
    
    
    
    def action_post(self):
        ''' draft -> posted '''
        # Do not allow posting if the account is required but not trusted
        for payment in self:
            if (
                payment.require_partner_bank_account
                and not payment.partner_bank_id.allow_out_payment
                and payment.payment_type == 'outbound'
            ):
                raise UserError(_(
                    "To record payments with %(method_name)s, the recipient bank account must be manually validated. "
                    "You should go on the partner bank account of %(partner)s in order to validate it.",
                    method_name=self.payment_method_line_id.name,
                    partner=payment.partner_id.display_name,
                ))
        self.filtered(lambda pay: pay.outstanding_account_id.account_type == 'asset_cash').state = 'paid'
        # Avoid going back one state when clicking on the confirm action in the payment list view and having paid expenses selected
        # We need to set values to each payment to avoid recomputation later
        print("_________base_post__________")
        self.filtered(lambda pay: pay.state in {False, 'draft', 'in_process','approved'}).state = 'in_process'
    
        for payment in self:
            if payment.move_id:
                payment.move_id.segment1 = payment.segment1 or False
                payment.move_id.segment2 = payment.segment2 or False
                payment.move_id.segment3 = payment.segment3 or False
                payment.move_id.segment4 = payment.segment4 or False
                payment.move_id.segment5 = payment.segment5 or False
                payment.move_id.segment6 = payment.segment6 or False
                payment.move_id.segment7 = payment.segment7 or False
                payment.move_id.segment8 = payment.segment8 or False
                payment.move_id.segment9 = payment.segment9 or False
                payment.move_id.segment10 = payment.segment10 or False
    
        return True
    
    
    
    api.depends(
        'state',
        'name',
        'partner_id',
        'amount',
        'currency_id',
        'company_id',
        'date',
        'payment_type',
    )
    def _compute_display_name(self):
        for payment in self:
            base_name = payment.name or _('Draft Payment')

           
            date_value = payment.date
            date_str = date_value.strftime('%d-%m-%Y') if date_value else ''

            
            partner_name = payment.partner_id.name or ''

            
            currency = payment.currency_id or payment.company_id.currency_id
            total_str = f"{currency.symbol or ''}{payment.amount:,.2f}" if payment.amount else ''

            
            parts = [p for p in [partner_name, date_str, total_str] if p]
            info = ', '.join(parts)

            
            if payment.state == 'draft':
                if payment.payment_type == 'outbound':
                    name = f"Draft Vendor Payment ({info})" if info else _("Draft Vendor Payment")
                elif payment.payment_type == 'inbound':
                    name = f"Draft Customer Payment ({info})" if info else _("Draft Customer Payment")
                else:
                    name = f"Draft Payment ({info})" if info else _("Draft Payment")

            
            else:
                name = f"{base_name} ({info})" if info else base_name

            payment.display_name = name
	
    
    
    
    
        