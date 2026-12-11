from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AccountAnalyticPlan(models.Model):
    _inherit = "account.analytic.plan"
    _description = 'Analytic Plans'
    # _order = 'segment_number asc'
    
    
    segments = fields.Selection([
          ('segment1','Segment 1'),
          ('segment2','Segment 2'),
          ('segment3','Segment 3'),
          ('segment4','Segment 4'),
          ('segment5','Segment 5'),
          ('segment6','Segment 6'),
          ('segment7','Segment 7'),
          ('segment8','Segment 8'),
          ('segment9','Segment 9'),
          ('segment10','Segment 10')
    ])

    segment_number = fields.Integer(compute="_compute_segment_number", store=True)

    @api.depends('segments')
    def _compute_segment_number(self):
        for rec in self:
            if rec.segments:
                rec.segment_number = int(rec.segments.replace("segment", ""))
            else:
                rec.segment_number = 0
    

    @api.onchange('segments')
    def _onchange_segments(self):
     if self.segments:
          duplicate = self.search([
               ('segments', '=', self.segments),
               ('id', '!=', self.id)
          ], limit=1)
          if duplicate:
               self.segments = False
               return {
                    'warning': {
                         'title': "Duplicate Segment",
                         'message': f"Segment {self.segments} is already assigned to another Analytic Plan. Please select another one."
                    }
               }

          seg_num = int(self.segments.replace("segment", ""))
          existing_segments = self.search([
               ('id', '!=', self.id),
               ('segments', '!=', False)
          ]).mapped('segments')

          existing_numbers = sorted(
               int(seg.replace("segment", "")) for seg in existing_segments
          )

          for i in range(1, seg_num):
               if i not in existing_numbers:
                    self.segments = False
                    return {
                         'warning': {
                         'title': "Invalid Segment Selection",
                         'message': f"You cannot assign Segment {seg_num} before Segment {i} is created."
                         }
                    }
                    
    def _strict_column_name(self):
        if not self:
            return False

        if len(self) > 1:
            return [rec._strict_column_name() for rec in self]

        try:
            return super(AccountAnalyticPlan, self)._strict_column_name()
        except ValueError:
            return False
        
     
    @api.depends('name', 'parent_id.display_name')
    @api.depends_context('lang')
    def _compute_display_name(self):
          # Don't call super — base impl reads complete_name (non-translated).
          # We're intentionally replacing it with a lang-aware version.
          for plan in self:
               if plan.parent_id:
                    plan.display_name = '%s / %s' % (plan.parent_id.display_name, plan.name)
               else:
                    plan.display_name = plan.name

    
    
