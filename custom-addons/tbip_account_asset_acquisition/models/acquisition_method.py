from odoo import _, api, fields, models
from odoo.exceptions import UserError


class AcquisitionMethodType(models.Model):
    _name = 'acquisition.method.type'
    _description = 'Asset Acquisition Method Type'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(
        required=True,
        help='Technical key used by the system (e.g. purchase, transfer, '
             'donation, natural). Built-in codes drive system behaviour '
             'and cannot be changed.',
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    is_system = fields.Boolean(
        string='Built-in', readonly=True,
        help='Built-in type used by system logic: its code cannot be '
             'changed and it cannot be deleted.',
    )

    _sql_constraints = [
        ('code_uniq', 'unique(code)', 'The type code must be unique.'),
    ]

    def write(self, vals):
        if 'code' in vals and any(
                t.is_system and t.code != vals['code'] for t in self):
            raise UserError(_(
                'The code of a built-in acquisition type cannot be changed.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_system(self):
        if any(self.mapped('is_system')):
            raise UserError(_(
                'Built-in acquisition types cannot be deleted. '
                'Archive them instead.'))


class AcquisitionMethod(models.Model):
    _name = 'acquisition.method'
    _description = 'Asset Acquisition Method'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    code = fields.Char()
    type_id = fields.Many2one(
        'acquisition.method.type', string='Type', required=True,
        ondelete='restrict',
    )
    # Kept with the same name and the same values as the old Selection so
    # every domain / invisible / python check using it keeps working.
    method_type = fields.Char(
        related='type_id.code', string='Type Code',
        store=True, index=True, readonly=True,
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
    )