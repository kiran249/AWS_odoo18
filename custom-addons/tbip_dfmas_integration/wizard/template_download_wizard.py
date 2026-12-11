from odoo import models, fields


class TemplateDownloadWizard(models.TransientModel):
    _name = 'debt.template.download.wizard'
    _description = 'Template Download Wizard'


    template_id = fields.Many2one(
        'debt.template',
        string='Template',
        required=True
    )

    def action_download(self):

        self.ensure_one()

        return {
            'type': 'ir.actions.act_url',
            'url':
                '/web/content/%s/%s/template_file/%s?download=true'
                % (
                    self.template_id._name,
                    self.template_id.id,
                    self.template_id.template_file_name
                ),
            'target': 'self',
        }