from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"
    
    
    # account_chapter_id=fields.Many2one(related="general_account_id.chapter_group_id",string="Group",store=True)
    # account_sub_chapter_id=fields.Many2one(related="general_account_id.account_chapter_id",string="Sub Group",store=True)
    is_commitment=fields.Boolean(string="Obligations")
    is_encumbrance = fields.Boolean(string="Commitment", default=False)
    
    @api.constrains('move_line_id', 'general_account_id')
    def _check_general_account_id(self):
        for line in self:
            pass
            # if line.move_line_id and line.general_account_id != line.move_line_id.account_id:
            #     raise ValidationError(_('The journal item is not linked to the correct financial account'))
            #


    