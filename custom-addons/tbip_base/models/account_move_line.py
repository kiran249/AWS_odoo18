from odoo import api, fields, models, _
from odoo.exceptions import UserError



class AccountMoveLine(models.Model):
    _inherit = "account.move.line"   
    
    @api.depends(
    'move_id.segment1',
    'move_id.segment2',
    'move_id.segment3',
    'move_id.segment4',
    'move_id.segment5',
    'move_id.segment6',
    'move_id.segment7',
    'move_id.segment8',
    'move_id.segment9',
    'move_id.segment10',
    )
    def _compute_analytic_distribution(self):
        for line in self:
            # if line.analytic_distribution:
            #     continue

            ids = []
            for i in range(1, 11):
                seg = getattr(line.move_id, f"segment{i}", False)
                if seg:
                    ids.append(str(seg.id))

            key = ",".join(ids)
            line.analytic_distribution = {key: 100} if key else {}
            
        
        
            
    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._compute_analytic_distribution()
        return lines
            
        
        
            
    # @api.model_create_multi
    # def create(self, vals_list):
    #     lines = super().create(vals_list)
    #     lines._compute_analytic_distribution()
    #     return lines
            