from odoo import fields, models,_
from odoo.exceptions import UserError


class CommentWizard(models.TransientModel):
    _inherit = "comment.wizard"
    _description = "Comment Wizard"
    
    
    
    
    
    # def add_comment(self):
    #     self.ensure_one()
    #
    #     already_commented = self.env["tier.review"].search_count([
    #         ("id", "in", self.review_ids.ids),
    #         ("done_by", "=", self.env.user.id),
    #         ("comment", "!=", False),
    #     ])
    #
    #     if already_commented:
    #         raise UserError(
    #             "Comment has already added."
    #         )
    #
    #     return super().add_comment()
    
    
    def add_comment(self):
        self.ensure_one()
        if self.validate_reject != "forward":
            already_commented = self.env["tier.review"].search_count([
                ("id", "in", self.review_ids.ids),
                ("done_by", "=", self.env.user.id),
                ("comment", "!=", False),
            ])

            if already_commented:
                raise UserError(
                    "Comment already added!"
                )

        return super().add_comment()
    
    
    
    
    

    
    