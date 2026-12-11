from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        res = super().session_info()
        res['dev_console_access'] = self.env.user.has_group(
            'tbip_dev_console.group_dev_console_access'
        )
        return res
