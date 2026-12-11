from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
import re


class ResPartnerBank(models.Model):
    _inherit = 'res.partner.bank'

  
    branch_partner_id = fields.Many2one(
        'res.partner',
        string='Branch',
        domain="[('parent_id', '=', partner_id)]"

    )
    bank_swift_code = fields.Char(string="BIC or Swift Code", related="bank_id.bic")
    change_justification = fields.Text(
        string="Reason", copy=False, tracking=True,
        help="Required when this bank account of an approved vendor is added or changed.",
    )
    approved_acc_number = fields.Char(copy=False, readonly=True)
    approved_bank_id = fields.Many2one("res.bank", copy=False, readonly=True)
    change_requires_reason = fields.Boolean(compute="_compute_change_requires_reason")
    country_id = fields.Many2one(
    'res.country',
    string='Country',
    related='partner_id.country_id',
    store=True,
    readonly=True,
    required=True,
)

    def _set_approved_baseline(self):
        """Called when the vendor is approved: current details become the approved ones."""
        for bank in self:
            bank.sudo().write({
                "approved_acc_number": bank.acc_number,
                "approved_bank_id": bank.bank_id.id,
                "change_justification": False,     
            })

    @api.depends("acc_number", "bank_id", "active", "approved_acc_number",
                 "approved_bank_id", "partner_id.bank_details_approved")
    def _compute_change_requires_reason(self):
        for bank in self:
            if bank.approved_acc_number:
                bank.change_requires_reason = (
                    (bank.acc_number or "") != bank.approved_acc_number
                    or bank.bank_id != bank.approved_bank_id
                    or not bank.active                     
                )
            else:
                # no baseline: a line added after the vendor was approved
                bank.change_requires_reason = bool(bank.partner_id.bank_details_approved)

    @api.onchange("acc_number", "bank_id")
    def _onchange_clear_change_justification(self):
        # details are back to the approved ones: the reason is no longer needed
        if not self.change_requires_reason:
            self.change_justification = False

    @api.constrains("acc_number", "bank_id", "active", "partner_id", "change_justification",
                    "approved_acc_number", "approved_bank_id")
    def _check_change_justification(self):
        if self.env.context.get("skip_bank_reason_check"):
            return
        for bank in self:
            if bank.change_requires_reason and not (bank.change_justification or "").strip():
                raise ValidationError(_(
                    "Changes to the bank details of an approved vendor must be justified. "
                    "Please fill the Reason for the account %s.", bank.acc_number))

    @api.constrains("acc_number", "bank_id")
    def _check_acc_number_chars(self):
        patterns = {}
        for rec in self:
            acc_number = (rec.acc_number or "").strip()
            if not acc_number:
                continue

            chars = rec.bank_id.bank_special_char_ids.mapped('name')
            key = tuple(sorted(chars))
            if key not in patterns:
                patterns[key] = re.compile(
                    rf"[A-Za-z0-9{re.escape(''.join(chars))}]+"
                )

            if not patterns[key].fullmatch(acc_number):
                msg = _("Bank Account Number can only contain letters and numbers")
                if chars:
                    msg += _(" and these special characters: %s", " ".join(chars))
                if rec.bank_id:
                    msg += _(" (bank: %s)", rec.bank_id.name)
                raise ValidationError(msg + ".")
    