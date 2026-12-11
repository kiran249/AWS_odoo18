from odoo import api, fields, models, _
from odoo.exceptions import UserError


class LoadStringsWizard(models.TransientModel):
    _name = 'translation.load.wizard'
    _description = 'Load / Create Translation Task'

    module_id = fields.Many2one(
        'ir.module.module', string='Module', required=True,
        domain="[('state', '=', 'installed')]")
    lang_id = fields.Many2one(
        'res.lang', string='Language', required=True,
        domain="[('active', '=', True)]")

    def action_open_task(self):
        self.ensure_one()
        Task = self.env['translation.task']
        task = Task.search([
            ('module_id', '=', self.module_id.id),
            ('lang_id', '=', self.lang_id.id),
        ], limit=1)
        if not task:
            task = Task.create({
                'module_id': self.module_id.id,
                'lang_id': self.lang_id.id,
            })
        return task.action_load_strings()
