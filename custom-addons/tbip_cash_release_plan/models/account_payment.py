from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError



class AccountPayment(models.Model):
    _inherit = "account.payment"
    
   
   
   
    enable_cash_plan_control=fields.Boolean(string="Enable Cash Plan Control",related="company_id.enable_cash_plan_control",readonly=False)
	
    
    def action_post(self):                            
        self.action_check_cash_plan()                    
        res = super(AccountPayment, self).action_post()
        return res
        
        

    

    def action_check_cash_plan(self):
        company = self.env.company
        enable_cash_plan_control = bool(company.enable_cash_plan_control)

        if not enable_cash_plan_control:
            return True

        exempted_orgs = company.exempted_org.ids

        for pay in self:

            if pay.payment_type != 'outbound':
                continue

            if pay.segment1 and pay.segment1.id in exempted_orgs:
                continue

            result = pay._check_cash_plan_for_payment()
            if isinstance(result, dict):
                return result

        return True

           
    def _check_cash_plan_for_payment(self):
        CashPlan = self.env['cash.plan.line']
    
        for pay in self:
            print("------------------------pay.segment1", pay.segment1)
            payment_date = pay.date
    
            payment_amount = abs(pay.amount)
           
            if not pay.segment1:
                raise UserError("Please select Segment1 before checking cash plan.")
    
            domain = [
                ('start_date', '<=', payment_date),
                ('end_date', '>=', payment_date),
                ('segment1', '=', pay.segment1.id),
            ]
            cash_plan = CashPlan.search(domain, limit=1)
    
            if not cash_plan:
                raise UserError("No Cash Plan found for Segment1 and date.")
    
            if cash_plan.available_cash < payment_amount:
                difference = payment_amount - cash_plan.available_cash
                
                raise UserError(
                    "Insufficient Cash Plan: Available %.2f, Required %.2f, Difference  %.2f"
                    % (cash_plan.available_cash, payment_amount,difference)
                )
                
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Success",
                "message": "Funds Availability is Successful!",
                "type": "success",
                
            }
        }
        
        
    

        
        
    
    
            


        
        

        
    
    