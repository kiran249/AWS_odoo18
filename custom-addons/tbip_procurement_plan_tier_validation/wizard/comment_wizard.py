from odoo import fields, models,api,_


class CommentWizard(models.TransientModel):
    _inherit = "comment.wizard"
    
    # def add_comment(self):
    #     self.ensure_one()
    #
    #     rec = self.env[self.res_model].browse(self.res_id)
    #     if self.comment:
    #         rec.message_post(
    #             body=_("Comment: %s") % self.comment,
    #             subtype_xmlid="mail.mt_comment",
    #         )
    #     return super().add_comment()