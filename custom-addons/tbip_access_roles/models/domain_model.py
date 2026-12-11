from odoo import api, fields, models


class DomainModel(models.Model):
    """Class for storing domain rules for models."""
    _name = 'domain.model'
    _description = 'Model Domain'

    name = fields.Text(string='Domain', default='[]', required=True)
    domain_model_name = fields.Char(string='Model', compute='_compute_domain_model_name')
    domain_model_id = fields.Many2one('ir.model', string='Model', domain="[('model', '!=', 'access.role')]")

    @api.depends('domain_model_id')
    def _compute_domain_model_name(self):
        """Computes the technical name of the selected model."""
        for record in self:
            record.domain_model_name = record.domain_model_id.model if record.domain_model_id else None
