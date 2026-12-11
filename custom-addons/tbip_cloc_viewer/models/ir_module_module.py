from odoo import models, _


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    def action_open_cloc_report(self):
        """Compute CLOC for this module and open the report wizard."""
        self.ensure_one()
        wizard = self.env['tbip.module.cloc.report'].create({
            'module_id': self.id,
        })
        wizard.action_compute()
        return {
            'type': 'ir.actions.act_window',
            'name': _("CLOC Report — %s", self.shortdesc or self.name),
            'res_model': 'tbip.module.cloc.report',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }
