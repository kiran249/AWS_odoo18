# -*- coding: utf-8 -*-
import logging
import base64
from urllib.parse import quote

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    # ── Bill Type fields ──────────────────────────────────────────────

    bill_type_priority = fields.Integer(
        string="Bill Priority",
        related="bill_type_id.priority",
        store=True,
    )

    bill_type_name = fields.Char(
        string="Bill Type Name",
        related="bill_type_id.name",
        store=True,translate=True
    )

    sub_status_id = fields.Many2one(
        "sub.status",
        string="Sub Status",
        default=lambda self: self._default_sub_status(), copy=False
    )

    status_type = fields.Selection(
        related="sub_status_id.status_type",
    )

    is_menu_visibility = fields.Boolean(default=True)

    treasury_type = fields.Selection(
    related="segment1.treasury_type",
    string="Treasury Type",
    store=True,
    readonly=False)

    priority_type_id = fields.Many2one(
        "priority.type",
        string="Priority",
        copy=False,
    )

    payment_mode = fields.Many2one(
    comodel_name="account.payment.mode",
    string="Payment Mode",
    domain="[('payment_type', '=', 'outbound')]",
    help="Preferred payment mode for this bill. Set from the payment order when "
         "the order's mode changes, but can also be set manually. Only outbound modes allowed.",)

    def _default_sub_status(self):
        model = self.env['ir.model']._get('account.move')
        status = self.env['sub.status'].search([
            ('status_type', '=', 'new'),
            ('model_ids', 'in', model.ids),
        ], limit=1)
        return status.id

    # @api.constrains('treasury_type', 'move_type')
    # def _check_treasury_type(self):
    #     for move in self:
    #         if move.move_type == 'in_invoice' and not move.treasury_type:
    #             raise ValidationError(_("Treasury Type is required for vendor bills."))
            

    def _check_treasury_type_selected(self):
        """Raise if any record has no treasury_type set.
        Call from methods that require the field before proceeding."""
        for move in self:
            if not move.treasury_type:
                raise ValidationError(_(
                    "Please select a Treasury Type for bill %s before proceeding.",
                    move.display_name))
            

    @api.onchange('treasury_type', 'segment1')
    def _onchange_check_self_processing_consistency(self):
        if not self.segment1 or not self.treasury_type:
            return
        org_self = self.segment1.self_processing
        if self.treasury_type == 'self_processing' and not org_self:
            raise ValidationError(_(
                "Organisation '%s' is not a self-processing department, "
                "so Treasury Type cannot be Self Processing. Please contact System Administrator.",
                self.segment1.display_name))
        

    @api.constrains('treasury_type', 'segment1')
    def _check_self_processing_consistency(self):
        for move in self:
            if not move.segment1 or not move.treasury_type:
                continue
            org_self = move.segment1.self_processing
            if move.treasury_type == 'self_processing' and not org_self:
                raise ValidationError(_(
                    "Organisation '%s' is not a self-processing department, "
                    "so Treasury Type cannot be Self Processing. Please contact System Administrator.",
                    move.segment1.display_name))

    # ── Treasury Notification Methods ─────────────────────────────────

    def _get_treasury_officers(self):
        group = self.env.ref(
            "tbip_bill_processing.group_treasury_inspection_officer",
            raise_if_not_found=False,
        )
        return group.users if group else self.env["res.users"]

    def _get_bill_url(self):
        self.ensure_one()
        return "%s/web#id=%s&model=account.move&view_type=form" % (
            self.get_base_url(),
            self.id,
        )

    # def _build_treasury_body(self):
    #     self.ensure_one()

    #     base_url = self.get_base_url()
    #     bill_url = self._get_bill_url()
    #     code_value = self.name if self.name and self.name != "/" else "BILL-%s" % self.id

    #     qr_src = (
    #         "%s/report/barcode?barcode_type=QR&amp;value=%s"
    #         "&amp;width=200&amp;height=200"
    #     ) % (base_url, quote(bill_url, safe=""))

    #     bar_src = (
    #         "%s/report/barcode?barcode_type=Code128&amp;value=%s"
    #         "&amp;width=600&amp;height=100&amp;humanreadable=1"
    #     ) % (base_url, quote(code_value, safe=""))

    #     return _(
    #         '<div>'
    #         '<p>Vendor bill <strong>%(name)s</strong> has been <strong>approved</strong>.</p>'
    #         '<p>Vendor: %(vendor)s<br/>Amount: %(amount)s %(currency)s</p>'
    #         '<table><tr>'
    #         '<td style="text-align:center;padding:8px;">'
    #         '<img src="%(qr)s" width="180" height="180"/><div>QR Code</div></td>'
    #         '<td style="text-align:center;padding:8px;">'
    #         '<img src="%(bar)s" height="90"/><div>Barcode</div></td>'
    #         '</tr></table>'
    #         '<p><a href="%(url)s">Open Vendor Bill</a></p>'
    #         '</div>'
    #     ) % {
    #         "name": self.name or "",
    #         "vendor": self.partner_id.display_name or "",
    #         "amount": self.amount_total,
    #         "currency": self.currency_id.name or "",
    #         "qr": qr_src,
    #         "bar": bar_src,
    #         "url": bill_url,
    #     }
    


    # def _get_candidate_processing_groups(self):
    #     self.ensure_one()
    #     if self.segment1.self_processing:
    #         return self.env.ref('tbip_bill_processing.group_self_processing')
    #     return (
    #         self.env.ref('tbip_bill_processing.group_central_treasury')
    #         | self.env.ref('tbip_bill_processing.group_provincial_treasury')
    #         | self.env.ref('tbip_bill_processing.group_district_treasury')
    #     )
    
    def _get_responsible_processing_group(self):
        self.ensure_one()
        if self.segment1.self_processing:
            return self.env.ref('tbip_bill_processing.group_self_processing')
        group_map = {
            'district_treasury': 'tbip_bill_processing.group_district_treasury',
            'provincial_treasury': 'tbip_bill_processing.group_provincial_treasury',
            'central_treasury': 'tbip_bill_processing.group_central_treasury',
        }
        xmlid = group_map.get(self.treasury_type)
        return self.env.ref(xmlid) if xmlid else self.env['res.groups']

    # def _notify_treasury_on_approval(self):
    #     officers = self._get_treasury_officers()
    #     partners = officers.partner_id

    #     if not partners:
    #         _logger.info("No Treasury Inspection Officers to notify.")
    #         return

    #     for move in self:
    #         try:
    #             subject = _("Vendor Bill Approved: %s") % (move.name or _("Draft"))
    #             body = move._build_treasury_body()

    #             move.message_notify(
    #                 partner_ids=partners.ids,
    #                 subject=subject,
    #                 body=body,
    #                 record_name=move.name,
    #             )

    #             move._send_treasury_email(partners, subject, body)

    #         except Exception as e:
    #             _logger.warning(
    #                 "Treasury notification failed for bill %s (id=%s): %s",
    #                 move.name,
    #                 move.id,
    #                 e,
    #             )

    # def _send_treasury_email(self, partners, subject, body):
    #     self.ensure_one()

    #     mail = self.env["mail.mail"].sudo().create({
    #         "subject": subject,
    #         "body_html": body,
    #         "email_from": self.company_id.email or self.env.user.email_formatted,
    #         "recipient_ids": [(6, 0, partners.ids)],
    #         "model": "account.move",
    #         "res_id": self.id,
    #         "auto_delete": False,
    #     })

    #     mail.send(raise_exception=False)

    def _treasury_code(self):
        self.ensure_one()
        if self.name and self.name != '/':
            return self.name
        return 'BILL-%s' % self.id


    def _render_treasury_pngs(self):
        self.ensure_one()
        Report = self.env['ir.actions.report']
        qr = Report.barcode('QR', self._get_bill_url(), width=200, height=200)
        bar = Report.barcode('Code128', self._treasury_code(),
                            width=600, height=100, humanreadable=1)
        return qr, bar
    

    def _treasury_barcode_data_uris(self):
        self.ensure_one()
        try:
            qr, bar = self._render_treasury_pngs()   # your existing method
            return {
                'qr': 'data:image/png;base64,%s' % base64.b64encode(qr).decode(),
                'bar': 'data:image/png;base64,%s' % base64.b64encode(bar).decode(),
            }
        except Exception as e:
            logging.getLogger(__name__).exception("treasury barcode failed: %s", e)
            return {'qr': '', 'bar': ''}
        

    
    def _notify_treasury_users(self):
        template = self.env.ref(
            'tbip_bill_processing.mail_template_bill_processing_ready')
        for move in self:
            if not move.segment1:
                continue
            group = move._get_responsible_processing_group()
            if not group:
                _logger.warning(
                    "Bill %s: no processing group for treasury_type %s",
                    move.name, move.treasury_type)
                continue

            org_and_parents = move.segment1
            parent = move.segment1.parent_id
            while parent:
                org_and_parents |= parent
                parent = parent.parent_id

            users = self.env['res.users'].search([
                ('groups_id', 'in', group.ids),
                ('allowed_segment1_ids', 'in', org_and_parents.ids),
                ('active', '=', True),
            ])
            if not users:
                _logger.warning(
                    "Bill %s: no users found in group %s for org %s",
                    move.name, group.name, move.segment1.display_name)
                continue

            emails = users.filtered('email').mapped('email')
            # if emails:
            #     uris = move._treasury_barcode_data_uris()   # {'qr':..., 'bar':...}
            #     template.with_context(
            #         qr_src=uris['qr'],
            #         bar_src=uris['bar'],
            #     ).send_mail(
            #         move.id,
            #         email_values={'email_to': ','.join(emails)},
            #         force_send=True,
            #     )

            if emails:
                uris = move._treasury_barcode_data_uris()
                body = template.with_context(
                    qr_src=uris['qr'], bar_src=uris['bar'],
                )._render_field('body_html', move.ids)[move.id]
                subject = template.with_context(
                    qr_src=uris['qr'], bar_src=uris['bar'],
                )._render_field('subject', move.ids)[move.id]

                self.env['mail.mail'].sudo().create({
                    'subject': subject,
                    'body_html': body,
                    'email_from': move.company_id.email or self.env.user.email_formatted,
                    'email_to': ','.join(emails),
                    'auto_delete': False,
                }).send(raise_exception=False)
                
            move.message_notify(
                partner_ids=users.partner_id.ids,
                body=_("Bill %s is validated by the head of the respective "
                    "department and ready for processing.", move.name),
                subject=_("Bill Ready for Processing"),
            )

    def button_draft(self):
        res = super().button_draft()
        SubStatus = self.env['sub.status']
        active_sub_status = SubStatus.search([
            ('status_type', '=', 'new'),
            ('model_ids.model', '=', self._name),
        ], limit=1)
        self.sudo().write({'sub_status_id': active_sub_status.id if active_sub_status else self.sub_status_id.id})
        return res

