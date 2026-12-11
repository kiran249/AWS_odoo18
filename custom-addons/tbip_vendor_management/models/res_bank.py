from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
import string



class ResBank(models.Model):
    _inherit = 'res.bank'

    bank_special_char_ids = fields.Many2many(
        'bank.acc.special.char',
        'res_bank_special_char_rel',
        'bank_id', 'char_id',
        string="Allowed Special Characters",
        help="Special characters accepted in account numbers of this bank, "
             "besides letters and numbers.",
    )

class BankAccSpecialChar(models.Model):
    _name = 'bank.acc.special.char'   
    _description = 'Bank Account Special Character'
    _order = 'name'

    name = fields.Char(required=True, size=1)

    _sql_constraints = [
        ('name_uniq', 'unique(name)', "This character is already defined."),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name'):
                vals['name'] = vals['name'].strip()
        return super().create(vals_list)

    @api.constrains('name')
    def _check_single_special_char(self):
        for rec in self:
            if len(rec.name or '') != 1 or rec.name not in string.punctuation:
                raise ValidationError(_(
                    "Enter one special character at a time, for example @ # $ %% &. "
                    "Letters, numbers, spaces and multiple characters are not allowed."
                ))
