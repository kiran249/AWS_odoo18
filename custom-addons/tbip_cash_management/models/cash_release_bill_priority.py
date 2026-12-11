from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CashReleaseBillPriority(models.Model):
    """One bill type's outstanding bills on a cash release, in bill type
    priority order: the basis Treasury reads to decide how much to release
    and which bills it should cover first.

    Stored when loaded, so an approved release keeps the basis it was decided
    on.
    """
    _name = 'cash.release.bill.priority'
    _description = 'Cash Release Bill Priority'
    _order = 'sequence, id'

    t1_release_id = fields.Many2one('cash.release.t1', ondelete='cascade', index=True)
    t2_release_id = fields.Many2one('cash.release.t2', ondelete='cascade', index=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company,
                                 readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id', readonly=True)
    sequence = fields.Integer(default=10)
    bill_type_id = fields.Many2one('bill.type', string='Bill Type', readonly=True)
    bill_type_label = fields.Char(string='Bill Type Name', compute='_compute_bill_type_label')
    priority = fields.Integer(string='Priority', readonly=True,
                              help='Bill type priority: 1 is paid first.')
    segment1 = fields.Many2one('account.analytic.account', string='Segment 1', readonly=True)
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2', readonly=True)
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3', readonly=True)
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4', readonly=True)
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5', readonly=True)
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6', readonly=True)
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7', readonly=True)
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8', readonly=True)
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9', readonly=True)
    segment10 = fields.Many2one('account.analytic.account', string='Segment 10', readonly=True)
    bill_count = fields.Integer(string='Bills', readonly=True)
    amount_due = fields.Monetary(
        string='Amount Due', readonly=True,
        help='Still owed on approved and posted vendor bills of this type that '
             'fall due by the end of the release period.')
    overdue_amount = fields.Monetary(
        string='Overdue', readonly=True,
        help='Part of the Amount Due already past its due date at the start '
             'of the release period.')
    cumulative_amount = fields.Monetary(
        string='Cumulative Amount', readonly=True,
        help='Amount Due of this type and of every type before it in priority '
             'order.')

    @api.depends('bill_type_id')
    def _compute_bill_type_label(self):
        for line in self:
            line.bill_type_label = line.bill_type_id.display_name or _('Unclassified')


class CashReleaseCommon(models.AbstractModel):
    _inherit = 'cash.release.common'

    def action_load_bill_priority(self):
        """Rebuild the Bill Priority table from the bills outstanding now."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("%s can only be refreshed while it is a draft.")
                                % (rec.name or _('This release')))
            if not rec.segment1:
                raise UserError(_("Set the organisation first."))
            # One row per bill type and segment combination of the bill.
            groups = {}
            for bill in rec._outstanding_bills(rec._bill_priority_organisations()):
                amount = rec._bill_amount_due(bill)
                if not amount:
                    continue
                key = (bill.bill_type_id,) + tuple(bill[f'segment{i}'] for i in range(1, 11))
                group = groups.setdefault(key, {'count': 0, 'due': 0.0, 'overdue': 0.0})
                group['count'] += 1
                group['due'] += amount
                if rec.date_from and bill.invoice_date_due and bill.invoice_date_due < rec.date_from:
                    group['overdue'] += amount

            commands = [(5, 0, 0)]
            cumulative = 0.0
            def sort_key(key):
                return (rec._bill_type_sort_key(key[0]),
                        tuple(seg.display_name or '' for seg in key[1:]))

            for index, key in enumerate(sorted(groups, key=sort_key), 1):
                bill_type, segments = key[0], key[1:]
                group = groups[key]
                cumulative += group['due']
                commands.append((0, 0, {
                    'sequence': index * 10,
                    'bill_type_id': bill_type.id or False,
                    'priority': bill_type.priority if bill_type else 0,
                    **{f'segment{i}': seg.id or False for i, seg in enumerate(segments, 1)},
                    'bill_count': group['count'],
                    'amount_due': group['due'],
                    'overdue_amount': group['overdue'],
                    'cumulative_amount': cumulative,
                }))
            rec.bill_priority_ids = commands
            rec.message_post(body=_(
                "Bill priority loaded: %(count)s outstanding bill(s), %(amount).2f due."
            ) % {
                'count': sum(g['count'] for g in groups.values()),
                'amount': cumulative,
            })
        return True

    @api.model
    def _relabel_bill_priority_segments(self, arch):
        """Name the Bill Priority segment columns after their analytic plans
        and hide the segments the company does not use."""
        allowed = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field[@name='bill_priority_ids']//field[starts-with(@name, 'segment')]"):
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', node.get('name'))], limit=1)
            if plan and plan in allowed:
                node.set('string', plan.name)
            else:
                node.set('column_invisible', '1')

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        form = res.get('views', {}).get('form')
        arch_src = form and form.get('arch')
        if not arch_src:
            return res
        # Another get_views override may already have turned the arch into
        # bytes; accept either and hand back the same type.
        is_bytes = isinstance(arch_src, bytes)
        if (b'bill_priority_ids' if is_bytes else 'bill_priority_ids') not in arch_src:
            return res
        arch = etree.fromstring(arch_src if is_bytes else arch_src.encode('utf-8'))
        self._relabel_bill_priority_segments(arch)
        form['arch'] = (etree.tostring(arch) if is_bytes
                        else etree.tostring(arch, encoding='unicode'))
        return res

    def action_view_priority_bills(self):
        """The outstanding bills behind the Bill Priority table, highest
        priority first."""
        self.ensure_one()
        return self._priority_bills_action(
            self._outstanding_bills(self._bill_priority_organisations()),
            _('Bills by Priority'))

    def _priority_bills_action(self, bills, name):
        """List of bills grouped by bill type, highest priority first."""
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'views': [
                (self.env.ref('tbip_cash_management.view_cash_release_priority_bill_list').id, 'list'),
                (False, 'form'),
            ],
            'search_view_id': [
                self.env.ref('tbip_cash_management.view_cash_release_priority_bill_search').id],
            'domain': [('id', 'in', bills.ids)],
            'context': {
                'create': False,
                'default_move_type': 'in_invoice',
                'search_default_group_bill_type': 1,
            },
        }


class CashReleaseT1(models.Model):
    _inherit = 'cash.release.t1'

    bill_priority_ids = fields.One2many('cash.release.bill.priority', 't1_release_id',
                                        string='Bill Priority')
    bill_amount_due = fields.Monetary(
        string='Outstanding Bills', currency_field='currency_id',
        compute='_compute_bill_amount_due',
        help='Total still owed on the bills in the Bill Priority table.')

    @api.depends('bill_priority_ids.amount_due')
    def _compute_bill_amount_due(self):
        for rec in self:
            rec.bill_amount_due = sum(rec.bill_priority_ids.mapped('amount_due'))

    def _bill_priority_organisations(self):
        # The release covers the ministry and every department under it.
        return self._subordinate_organisations(include_self=True)


class CashReleaseT2(models.Model):
    _inherit = 'cash.release.t2'

    bill_priority_ids = fields.One2many('cash.release.bill.priority', 't2_release_id',
                                        string='Bill Priority')
    bill_amount_due = fields.Monetary(
        string='Outstanding Bills', currency_field='currency_id',
        compute='_compute_bill_amount_due',
        help='Total still owed on the bills in the Bill Priority table.')

    @api.depends('bill_priority_ids.amount_due')
    def _compute_bill_amount_due(self):
        for rec in self:
            rec.bill_amount_due = sum(rec.bill_priority_ids.mapped('amount_due'))

    def _bill_priority_organisations(self):
        return self.allocation_org_ids


class CashReleaseT2Line(models.Model):
    _inherit = 'cash.release.t2.line'

    def action_view_organisation_bills(self):
        """This organisation's outstanding bills for the period, highest
        priority first."""
        self.ensure_one()
        release = self.release_id
        if not self.segment1:
            raise UserError(_("Set the organisation on the line first."))
        return release._priority_bills_action(
            release._outstanding_bills(self.segment1),
            _('Bills by Priority: %s') % self.segment1.display_name)
