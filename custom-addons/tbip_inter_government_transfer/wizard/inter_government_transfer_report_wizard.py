from odoo import fields, models, _, api
from odoo.exceptions import UserError
from lxml import etree
from datetime import date


class InterGovernmentTransferReportWizard(models.TransientModel):
    _name = 'inter.government.transfer.report.wizard'
    _description = 'Inter-Government Transfer Report Wizard'

    date_from = fields.Date(
        string='Date From',
    )

    date_to = fields.Date(
        string='Date To',
    )

    from_journal_id = fields.Many2one(
        'account.journal',
        string='From Journal',
    )

    to_journal_id = fields.Many2one(
        'account.journal',
        string='To Journal',
    )

    segment1_from_id = fields.Many2one(
        'account.analytic.account',
        string='From Segment 1',
    )

    segment1_to_id = fields.Many2one(
        'account.analytic.account',
        string='To Segment 1',
    )

    state_filter = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
            ('posted', 'Posted'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
    )

    state = fields.Selection(
        [
            ('filters', 'Filters'),
            ('preview', 'Preview'),
        ],
        string='State',
        default='filters',
        required=True,
    )

    transfer_ids = fields.Many2many(
        'account.move',
        string='Transfers',
    )

    preview_html = fields.Html(
        string='Preview',
        sanitize=False,
    )

    # =========================================================
    # DYNAMIC SEGMENT 1 DOMAIN / LABEL
    # =========================================================

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)

        user = self.env.user
        AnalyticPlan = self.env['account.analytic.plan']
        AnalyticAccount = self.env['account.analytic.account']

        plan = AnalyticPlan.search(
            [('segments', '=', 'segment1')],
            limit=1,
        )

        if not plan:
            return res

        view_meta = res['views'].get('form')

        if not view_meta:
            return res

        arch_str = view_meta.get('arch')

        if not arch_str:
            return res

        try:
            arch = etree.fromstring(
                arch_str
                if isinstance(arch_str, bytes)
                else arch_str.encode('utf-8')
            )
        except Exception:
            return res

        allowed_values = getattr(
            user,
            'allowed_segment1_ids',
            AnalyticAccount,
        )

        allowed_ids = allowed_values.ids

        if allowed_ids:
            domain = (
                "[('id','child_of',%s),"
                "('block_entries','=',False)]"
                % allowed_ids
            )
        else:
            domain = (
                "[('plan_id','=',%s),"
                "('block_entries','=',False)]"
                % plan.id
            )

        label = plan.name or 'Segment 1'

        from_label = _('From %s') % label

        for node in arch.xpath("//field[@name='segment1_from_id']"):
            node.set('string', from_label)
            node.set('domain', domain)

        to_label = _('To %s') % label

        for node in arch.xpath("//field[@name='segment1_to_id']"):
            node.set('string', to_label)
            node.set('domain', domain)

        view_meta['arch'] = etree.tostring(
            arch,
            encoding='unicode',
        )

        return res

    # =========================================================
    # GET TRANSFERS
    # =========================================================

    def _get_transfers(self):
        self.ensure_one()

        domain = [
            ('inter_government_transfer', '=', True),
            ('journal_payment_type', '=', 'contra'),
        ]

        if self.date_from:
            domain.append(('date', '>=', self.date_from))

        if self.date_to:
            domain.append(('date', '<=', self.date_to))

        if self.from_journal_id:
            domain.append(('from_journal', '=', self.from_journal_id.id))

        if self.to_journal_id:
            domain.append(('to_journal', '=', self.to_journal_id.id))

        if self.segment1_from_id:
            domain.append(('segment1_from', '=', self.segment1_from_id.id))

        if self.segment1_to_id:
            domain.append(('segment1_to', '=', self.segment1_to_id.id))

        if self.state_filter:
            domain.append(('state', '=', self.state_filter))

        return self.env['account.move'].search(
            domain,
            order='date desc, id desc',
        )

    # =========================================================
    # PREVIEW
    # =========================================================

    def action_preview(self):
        self.ensure_one()

        transfers = self._get_transfers()

        if not transfers:
            raise UserError(
                _("No Inter-Government Transfers found for the selected filters.")
            )

        self.transfer_ids = [(6, 0, transfers.ids)]
        self.state = 'preview'

        duration = 0
        if self.date_from and self.date_to:
            duration = (self.date_to - self.date_from).days + 1

        currency_totals = self.env[
            'report.tbip_inter_government_transfer.igt_report_pdf'
        ]._get_currency_totals(transfers)

        self.preview_html = self.env['ir.qweb']._render(
            'tbip_inter_government_transfer.inter_government_transfer_report_templates',
            {
                'docs': transfers,
                'currency_totals': currency_totals,
                'date_from': self.date_from,
                'date_to': self.date_to,
                'duration': duration,
                'report_date': date.today(),
            }
        )

        return {
            'type': 'ir.actions.act_window',
            'name': _('Inter-Government Transfer Report'),
            'res_model': 'inter.government.transfer.report.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }

    # =========================================================
    # BACK
    # =========================================================

    def action_back(self):
        self.ensure_one()

        self.write({
            'state': 'filters',
            'preview_html': False,
            'transfer_ids': [(5, 0, 0)],
        })

        return {
            'type': 'ir.actions.act_window',
            'name': _('Inter-Government Transfer Report'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    # =========================================================
    # PRINT PDF
    # =========================================================

    def action_print_pdf(self):
        self.ensure_one()

        transfers = self._get_transfers()

        if not transfers:
            raise UserError(
                _("No Inter-Government Transfers found for the selected filters.")
            )

        data = {
            'transfer_ids': transfers.ids,
            'date_from': self.date_from.isoformat() if self.date_from else False,
            'date_to': self.date_to.isoformat() if self.date_to else False,
        }

        return self.env.ref(
            'tbip_inter_government_transfer.action_inter_government_transfer_report_pdf'
        ).report_action(
            transfers,
            data=data,
        )