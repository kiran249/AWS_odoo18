# -*- coding: utf-8 -*-

from odoo import models, fields,api,_
from odoo.exceptions import ValidationError


class ResUsers(models.Model):
    _inherit = "res.users"

    user_login_time_validation = fields.Boolean("User Login Time Validation")
    start_datetime = fields.Datetime("Start Date & Time")
    end_datetime = fields.Datetime("End Date & Time")
    login_message = fields.Char("Messages")

    @api.constrains('user_login_time_validation')
    def _prevent_admin_user_validation(self):
        for user in self:
            if user.user_login_time_validation and user.has_group('base.group_system'):
                raise ValidationError(
                    _("Login time validation cannot be enabled for the Administrator user.")
                )
