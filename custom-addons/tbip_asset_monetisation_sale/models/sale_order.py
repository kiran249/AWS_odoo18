import json

from lxml import etree

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class SaleOrder(models.Model):
    _name = "sale.order"
    _inherit = ['sale.order', "mail.thread", "mail.activity.mixin", 'auth.document.mixin']


    is_monetisation = fields.Boolean(
        string='Asset Monetisation', copy=False,
        help="Marks this order as an asset monetisation transaction "
             "(sale or rental of a government asset).",
    )
    monetisation_type = fields.Selection(
        [('sale', 'Sale'), ('rental', 'Rental'), ('lease', 'Lease')],
        string='Monetisation Type', copy=False,
    )
    show_confirm_button = fields.Boolean(
        compute='_compute_show_confirm_button', store=False)

    @api.depends('state', 'is_monetisation')
    def _compute_show_confirm_button(self):
        for order in self:
            if order.is_monetisation:
                order.show_confirm_button = order.state == 'approved'
            else:
                order.show_confirm_button = order.state in ('draft', 'sent')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Enforce the monetisation flag/type from the action context so
            # a record created in the Sale menu is always a sale, and one
            # created in the Rental menu is always a rental.
            if self.env.context.get('default_is_monetisation'):
                vals.setdefault('is_monetisation', True)
                ctx_type = self.env.context.get('default_monetisation_type')
                if ctx_type and not vals.get('monetisation_type'):
                    vals['monetisation_type'] = ctx_type
            # Asset sale reference: <Organisation code>/<Year>/AM00001
            if (vals.get('is_monetisation')
                    and vals.get('monetisation_type') == 'sale'
                    and vals.get('name', _('New')) == _('New')):
                vals['name'] = self._get_asset_sale_reference(vals)
        return super().create(vals_list)

    @api.model
    def _get_asset_sale_reference(self, vals):
        org = self.env['account.analytic.account'].browse(vals.get('segment1'))
        if not org:
            raise UserError(_(
                "Select the Organisation before saving the asset sale."))
        if not org.code:
            raise UserError(_(
                "Organisation %s has no code. Set its code before "
                "creating an asset sale.", org.display_name))
        if vals.get('date_order'):
            seq_date = fields.Datetime.context_timestamp(
                self, fields.Datetime.to_datetime(vals['date_order']))
        else:
            seq_date = fields.Datetime.context_timestamp(
                self, fields.Datetime.now())
        company_id = vals.get('company_id') or self.env.company.id
        number = self.env['ir.sequence'].with_company(company_id).next_by_code(
            'sale.order.asset.monetisation', sequence_date=seq_date)
        if not number:
            raise UserError(_(
                "The Asset Monetisation Sale sequence is missing."))
        return '%s/%s/%s' % (org.code, seq_date.year, number)
    
    # Sale-specific
    effective_date = fields.Date(string='Effective Date', copy=False)
    sale_reason = fields.Html(string='Reason for Sale', copy=False)

    # Rental period
    rental_start = fields.Datetime(string='Rental Start', copy=False)
    rental_end = fields.Datetime(string='Rental End', copy=False)

    # Lease (cash-basis, public-sector lessor: no accrual accounting)
    lease_start = fields.Date(string='Lease Start', copy=False)
    lease_end = fields.Date(string='Lease End', copy=False)
    lease_conditions = fields.Text(string='Special Conditions', copy=False)

    # Order-level periodicity unit (generic for the whole order, not per
    # asset). Rental and lease use different option sets.
    rental_unit = fields.Selection(
        [('hourly', 'Hourly'), ('daily', 'Daily'),
         ('weekly', 'Weekly'), ('monthly', 'Monthly'),
         ('quarterly', 'Quarterly')],
        string='Rental Period', copy=False)
    lease_unit = fields.Selection(
        [('quarterly', 'Quarterly'), ('semi_annual', 'Semi-Annually'),
         ('yearly', 'Yearly')],
        string='Lease Period', copy=False)

    is_returned = fields.Boolean(
        string='Returned', default=False, copy=False, tracking=True,
        help='Set once the rented/leased assets have been returned and '
             'released for other processes.')

    # monetisation_document_ids = fields.One2many(
    #     'asset.monetisation.document', 'order_id',
    #     string='Authorization Documents', copy=False,
    # )
    rental_contract_ids = fields.One2many(
        'rental.order.contract', 'sale_order_id',
        string='Rental Contracts', copy=False,
    )
    mapped_contract_id = fields.Many2one(
        'rental.order.contract', string='Map Existing Contract', copy=False,
        domain="[('sale_order_id', '=', False), "
               "('contract_status', 'in', ('new', 'confirmed'))]",
        help="For manual contract creation: select an existing contract to "
             "link to this order and pull its terms.",
    )
    rental_contract_count = fields.Integer(
        compute='_compute_rental_contract_count')
    rental_contract_reference = fields.Char(
        string='Contract Reference', compute='_compute_rental_contract_ref',
        store=False, readonly=True,
    )
    contract_auto_create = fields.Boolean(
        compute='_compute_contract_flags')
    contract_renewable = fields.Boolean(
        compute='_compute_contract_flags')

    def _compute_rental_contract_count(self):
        for order in self:
            order.rental_contract_count = len(order.rental_contract_ids)

    def _compute_rental_contract_ref(self):
        for order in self:
            refs = order.rental_contract_ids.mapped('reference_no')
            order.rental_contract_reference = ', '.join(refs) if refs else ''

    @api.depends('rental_contract_ids.contract_status', 'monetisation_type')
    def _compute_contract_flags(self):
        auto = self._is_auto_contract()
        for order in self:
            order.contract_auto_create = auto
            contracts = order.rental_contract_ids
            order.contract_renewable = bool(contracts) and all(
                c.contract_status == 'expired' for c in contracts)

    # Segments (organisation / location hierarchy) - mirrors acquisition
    segment1 = fields.Many2one(
        'account.analytic.account', string='Organisation', copy=False)
    segment2 = fields.Many2one(
        'account.analytic.account', string='Segment 2', copy=False)
    segment3 = fields.Many2one(
        'account.analytic.account', string='Segment 3', copy=False)
    segment4 = fields.Many2one(
        'account.analytic.account', string='Segment 4', copy=False)
    segment5 = fields.Many2one(
        'account.analytic.account', string='Segment 5', copy=False)
    segment6 = fields.Many2one(
        'account.analytic.account', string='Segment 6', copy=False)
    segment7 = fields.Many2one(
        'account.analytic.account', string='Segment 7', copy=False)
    segment8 = fields.Many2one(
        'account.analytic.account', string='Segment 8', copy=False)
    segment9 = fields.Many2one(
        'account.analytic.account', string='Segment 9', copy=False)
    segment10 = fields.Many2one(
        'account.analytic.account', string='Segment 10', copy=False)

    
    def _check_lease_payment_term(self):
        for order in self:
            print('sssssssssssssssssssssssssss')
            if not order.payment_term_id:
                raise ValidationError(_(
                    "Payment Terms is required for a lease."))

    def write(self, vals):
        res = super().write(vals)
        leases = self.filtered(
            lambda o: o.is_monetisation
            and o.monetisation_type == 'lease'
            and o.state in ('draft', 'sent'))    
        if leases:
            leases._check_lease_payment_term()
        return res

    def action_confirm(self):
        # Mirrors the purchase order pattern: a monetisation order is
        # confirmed from the 'approved' state (set by tier validation).
        # Odoo core action_confirm only accepts draft/sent, so we handle
        # approved monetisation orders here and run the standard sale
        # confirmation, while normal sale orders fall through to core.
        monetisations = self.filtered(
            lambda o: o.is_monetisation and o.state == 'approved')
        others = self - monetisations

        not_approved = self.filtered(
            lambda o: o.is_monetisation and o.state != 'approved')
        if not_approved:
            raise UserError(_(
                "This asset monetisation must be approved before it can "
                "be confirmed."))

        for order in monetisations:
            if order.monetisation_type == 'rental':
                if not (order.rental_start and order.rental_end):
                    raise UserError(_(
                        "Set the rental start and end before confirming."))
                if order.rental_end < order.rental_start:
                    raise UserError(_(
                        "Rental end must be after the rental start."))
            if order.monetisation_type == 'lease':
                if not (order.lease_start and order.lease_end):
                    raise UserError(_(
                        "Set the lease start and end before confirming."))
                if order.lease_end < order.lease_start:
                    raise UserError(_(
                        "Lease end must be after the lease start."))
            # Guard against confirming a conflicting order for an asset that
            # is already encumbered by another confirmed monetisation.
            for line in order.order_line.filtered('asset_id'):
                asset = line.asset_id
                if asset.encumbrance and asset.encumbrance != 'none':
                    label = dict(
                        asset._fields['encumbrance'].selection).get(
                        asset.encumbrance)
                    raise UserError(_(
                        "Asset %s is already %s and cannot be confirmed on "
                        "another monetisation until it is released."
                    ) % (asset.code or asset.name, label))

        res = True
        if others:
            res = super(SaleOrder, others).action_confirm()

        # Run the standard sale confirmation for approved monetisation
        # orders (moves them to 'sale' and runs core post-confirm), then
        # apply the asset-side effects.
        for order in monetisations:
            order.write({'state': 'sale', 'date_order': fields.Datetime.now()})
            order._action_confirm()
            order._apply_monetisation()

        return res

    @api.onchange('mapped_contract_id')
    def _onchange_mapped_contract(self):
        """Manual mode: pull basic terms from the mapped contract into the
        order (dates, unit, amount, counterparty)."""
        c = self.mapped_contract_id
        if not c:
            return
        if c.partner_id:
            self.partner_id = c.partner_id
        if self.monetisation_type == 'rental':
            if c.date_start:
                self.rental_start = c.date_start
            if c.date_end:
                self.rental_end = c.date_end
            if c.periodicity_unit in dict(
                    self._fields['rental_unit'].selection):
                self.rental_unit = c.periodicity_unit
        elif self.monetisation_type == 'lease':
            if c.date_start:
                self.lease_start = c.date_start.date() \
                    if hasattr(c.date_start, 'date') else c.date_start
            if c.date_end:
                self.lease_end = c.date_end.date() \
                    if hasattr(c.date_end, 'date') else c.date_end
            if c.periodicity_unit in dict(
                    self._fields['lease_unit'].selection):
                self.lease_unit = c.periodicity_unit

    @api.onchange('rental_start', 'rental_end', 'rental_unit')
    def _onchange_rental_period(self):
        """Recompute each rental line's quantity when the period or the
        order-level rental unit changes."""
        if self.monetisation_type != 'rental' or not self.rental_unit:
            return
        duration = self._rental_duration(
            self.rental_start, self.rental_end, self.rental_unit)
        if duration:
            for line in self.order_line.filtered('asset_id'):
                line.product_uom_qty = duration

    @api.model
    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        if self.is_monetisation:
            vals.update({
                'is_monetisation_invoice': True,
                'monetisation_origin': self.monetisation_type,
                'monetisation_order_id': self.id,
                'effective_date': self.effective_date,
                'segment1': self.segment1.id,
                'segment2': self.segment2.id,
                'segment3': self.segment3.id,
                'segment4': self.segment4.id,
                'segment5': self.segment5.id,
                'segment6': self.segment6.id,
                'segment7': self.segment7.id,
                'segment8': self.segment8.id,
                'segment9': self.segment9.id,
                'segment10': self.segment10.id,
            })

        elif not self.is_monetisation:
            
            vals.update({
                'segment1': self.segment1.id,
                'segment2': self.segment2.id,
                'segment3': self.segment3.id,
                'segment4': self.segment4.id,
                'segment5': self.segment5.id,
                'segment6': self.segment6.id,
                'segment7': self.segment7.id,
                'segment8': self.segment8.id,
                'segment9': self.segment9.id,
                'segment10': self.segment10.id,
            })
        return vals

    def _rental_duration(self, start, end, unit):
        if not (start and end) or end < start:
            return 0
        total_seconds = (end - start).total_seconds()
        hours = total_seconds / 3600.0
        days = total_seconds / 86400.0
        if unit == 'hourly':
            return max(1, round(hours))
        if unit == 'daily':
            return max(1, round(days))
        if unit == 'weekly':
            return max(1, round(days / 7.0))
        if unit == 'monthly':
            return max(1, round(days / 30.0))
        if unit == 'quarterly':
            return max(1, round(days / 90.0))
        return max(1, round(days))

    def _rental_instalment_plan(self):
        """Return (number_of_instalments, relativedelta_step_kwargs) based
        on the order-level rental unit across the rental period."""
        self.ensure_one()
        unit = self.rental_unit or 'monthly'
        count = self._rental_duration(
            self.rental_start, self.rental_end, unit) or 1
        step_map = {
            'hourly': {'hours': 1},
            'daily': {'days': 1},
            'weekly': {'weeks': 1},
            'monthly': {'months': 1},
            'quarterly': {'months': 3},
        }
        return count, step_map.get(unit, {'months': 1})

    def _lease_instalment_plan(self):
        """Return (number_of_instalments, relativedelta_step_kwargs) based
        on the lease unit across the lease term. Lease periods are
        quarterly / semi-annual / yearly."""
        self.ensure_one()
        unit = self.lease_unit or 'yearly'
        step_map = {
            'quarterly': ({'months': 3}, 3),
            'semi_annual': ({'months': 6}, 6),
            'yearly': ({'months': 12}, 12),
        }
        step_kwargs, months_per = step_map.get(unit, ({'months': 12}, 12))
        start = self.lease_start
        end = self.lease_end
        if not (start and end) or end < start:
            months = 1
        else:
            months = ((end.year - start.year) * 12
                      + (end.month - start.month)) + 1
        # Number of instalments = whole periods covering the term.
        count = max(1, -(-months // months_per))  # ceil division
        return count, step_kwargs

    def _apply_monetisation(self):
        """On confirmation, mark the linked assets according to type.
        No automatic disposal; assets are flagged sold/rented instead,
        with a back-reference to this transaction."""
        self.ensure_one()
        lines = self.order_line.filtered('asset_id')
        if not lines:
            return
        if self.monetisation_type == 'sale':
            # The asset is only held while the buyer pays. It becomes Sold
            # (and Disposed) once every invoice of the sale is paid - see
            # _check_sale_settled in payment_schedule.py.
            lines.mapped('asset_id').write({
                'encumbrance': 'sale_in_progress',
                'monetisation_order_id': self.id,
            })
            if self.sale_instalment_count > 1:
                # one planned instalment per invoice; with a single
                # instalment the normal one-invoice sale flow is unchanged
                self.action_compute_payment_schedule()
            self._check_sale_settled()   # a zero-value sale is settled at once
        elif self.monetisation_type == 'rental':
            for line in lines:
                line.asset_id.write({
                    'encumbrance': 'rented',
                    'monetisation_order_id': self.id,
                })
            # Manual mode: attach the mapped contract to this order.
            if self.mapped_contract_id and not self.mapped_contract_id.sale_order_id:
                self.mapped_contract_id.write({
                    'sale_order_id': self.id,
                    'contract_status': 'confirmed',
                })
            # Auto-create rental contracts if configured, unless a contract
            # was already mapped/created manually for this order.
            if self._is_auto_contract() and not self.rental_contract_ids:
                self._create_rental_contracts()
            # Always build the payment schedule on confirmation so it is
            # never missed for a rental order.
            self.action_compute_payment_schedule()
        elif self.monetisation_type == 'lease':
            for line in lines:
                line.asset_id.write({
                    'encumbrance': 'leased',
                    'monetisation_order_id': self.id,
                })
            # Manual mode: attach the mapped contract to this order.
            if self.mapped_contract_id and not self.mapped_contract_id.sale_order_id:
                self.mapped_contract_id.write({
                    'sale_order_id': self.id,
                    'contract_status': 'confirmed',
                })
            # Auto-create lease contracts if configured, unless a contract
            # was already mapped/created manually for this order.
            if self._is_auto_contract() and not self.rental_contract_ids:
                self._create_lease_contracts()
            # Always build the payment schedule on confirmation so it is
            # never missed for a lease order.
            self.action_compute_payment_schedule()
        return True

    def _create_lease_contracts(self):
        """Create a lease contract per line (cash-basis, no accounting)."""
        self.ensure_one()
        Contract = self.env['rental.order.contract']
        for line in self.order_line.filtered('asset_id'):
            Contract.create({
                'partner_id': self.partner_id.id,
                'product_id': line.product_id.id,
                'asset_id': line.asset_id.id,
                'qty': line.product_uom_qty,
                'unit_price': line.price_unit,
                'date_start': self.lease_start,
                'date_end': self.lease_end,
                'periodicity_unit': self.lease_unit,
                'sale_order_id': self.id,
                'rental_order_line_id': line.id,
                'contract_status': 'confirmed',
            })
        return True

    def _create_rental_contracts(self):
        """Create a rental contract per rental line."""
        self.ensure_one()
        Contract = self.env['rental.order.contract']
        for line in self.order_line.filtered('asset_id'):
            Contract.create({
                'partner_id': self.partner_id.id,
                'product_id': line.product_id.id,
                'asset_id': line.asset_id.id,
                'qty': line.product_uom_qty,
                'unit_price': line.price_unit,
                'date_start': self.rental_start,
                'date_end': self.rental_end,
                'periodicity_unit': self.rental_unit,
                'sale_order_id': self.id,
                'rental_order_line_id': line.id,
                'contract_status': 'confirmed',
            })
        return True

    def _is_auto_contract(self):
        self.ensure_one()
        param = ('tbip_asset_monetisation_sale.lease_contract_creation'
                 if self.monetisation_type == 'lease'
                 else 'tbip_asset_monetisation_sale.rental_contract_creation')
        return self.env['ir.config_parameter'].sudo().get_param(
            param, 'auto') == 'auto'

    def action_create_rental_contracts(self):
        """Manual creation of rental contracts (only when config is manual)."""
        self.ensure_one()
        if self.monetisation_type != 'rental':
            raise UserError(_("Contracts apply to rentals only."))
        if self._is_auto_contract():
            raise UserError(_(
                "Contract creation is set to automatic. Contracts are "
                "created on confirmation; manual creation is disabled."))
        self._create_rental_contracts()
        return self.action_view_rental_contracts()

    def action_view_rental_contracts(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rental Contracts'),
            'res_model': 'rental.order.contract',
            'view_mode': 'list,form',
            'domain': [('sale_order_id', '=', self.id)],
            'context': {'default_sale_order_id': self.id},
        }

    def action_renew_contract(self):
        """Renew the rental: only allowed once the existing contract(s)
        have expired."""
        self.ensure_one()
        if self.monetisation_type != 'rental':
            raise UserError(_("Only rentals can be renewed."))
        contracts = self.rental_contract_ids
        if not contracts:
            raise UserError(_("There is no contract to renew."))
        if any(c.contract_status != 'expired' for c in contracts):
            raise UserError(_(
                "Renewal is only allowed when the current contract has "
                "expired."))
        self._create_rental_contracts()
        self.message_post(body=_("Rental renewed; new contract created."))
        return self.action_view_rental_contracts()

    def action_return_rental(self):
        """Close a rental: release the linked assets (encumbrance -> none)
        so they are available for other processes."""
        for order in self:
            if order.monetisation_type != 'rental':
                raise UserError(_("Only rentals can be returned."))
            if order.is_returned:
                raise UserError(_(
                    "This rental has already been returned. The assets are "
                    "released and available for other processes."))
            order.order_line.mapped('asset_id').write({'encumbrance': 'none'})
            order.is_returned = True
            order.message_post(body=_(
                "Rental returned; assets released and available for other "
                "processes."))
        return True

    def action_return_lease(self):
        """Close a lease: release the linked assets (encumbrance -> none)
        so they are available for other processes."""
        for order in self:
            if order.monetisation_type != 'lease':
                raise UserError(_("Only leases can be returned."))
            if order.is_returned:
                raise UserError(_(
                    "This lease has already been returned. The assets are "
                    "released and available for other processes."))
            order.order_line.mapped('asset_id').write({'encumbrance': 'none'})
            order.is_returned = True
            order.message_post(body=_(
                "Lease returned; assets released and available for other "
                "processes."))
        return True

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        form_meta = res['views'].get('form')
        if not form_meta:
            return res
        arch_str = form_meta.get('arch')
        if not arch_str:
            return res
        try:
            if isinstance(arch_str, bytes):
                arch = etree.fromstring(arch_str)
            else:
                arch = etree.fromstring(arch_str.encode('utf-8'))
        except Exception:
            return res
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
        for node in arch.xpath("//field"):
            field_name = node.get('name')
            if not field_name or not field_name.startswith('segment'):
                continue
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', field_name)], limit=1,
            )
            if not plan or plan not in company_allowed_plans:
                node.set('invisible', '1')
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue
            node.set('string', plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(
                user, allowed_field, self.env['account.analytic.account'],
            )
            allowed_ids = allowed_values.ids
            if allowed_ids:
                node.set(
                    'domain',
                    f"[('id','child_of',{allowed_ids}),"
                    f"('block_entries','=',False)]",
                )
            else:
                node.set(
                    'domain',
                    f"[('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]",
                )
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res

    @api.onchange('lease_start', 'lease_end', 'monetisation_type')
    def onchange_date(self):
        today = fields.Date.context_today(self)
        for order in self:
            if not order.is_monetisation or order.monetisation_type != 'lease':
                continue
            if (
                    order.lease_start
                    and order.state in ('draft', 'sent')
                    and order.lease_start < today
            ):
                raise ValidationError(_(
                    "Lease Start date cannot be in the past."))
            if (
                    order.lease_start
                    and order.lease_end
                    and order.lease_end < order.lease_start
            ):
                raise ValidationError(_(
                    "Lease End date must be after the Lease Start date."))    


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    asset_id = fields.Many2one(
        'asset.asset', string='Asset',
        domain="[('state', '=', 'running'), ('encumbrance', '=', 'none')]",
        help="The register asset being sold or rented. Only running, "
             "unencumbered assets are selectable.",
    )
    asset_book_value = fields.Monetary(
        string='Book Value', related='asset_id.net_book_value', readonly=True,
    )
    asset_category_id = fields.Many2one(
        related='asset_id.category_id', string='Asset Category', readonly=True,
    )
    asset_organization = fields.Many2one(
        related='asset_id.segment1', string='Ownership', readonly=True,
    )
    asset_state = fields.Selection(
        related='asset_id.state', string='Asset Status', readonly=True,
    )

    def _prepare_invoice_line(self, **optional_values):
        vals = super()._prepare_invoice_line(**optional_values)
        if self.asset_id:
            vals['asset_id'] = self.asset_id.id
        # Propagate the order's segments to the invoice line as an analytic
        # distribution, so monetisation invoices carry the same analytic
        # dimensions (and budget consumption) as the order. NOTE: segment1..
        # segment10 are HEADER fields on account.move only - they do NOT
        # exist on account.move.line, so they must NOT be written here; the
        # header segments are set separately in _prepare_invoice.
        order = self.order_id
        seg_ids = []
        for i in range(1, 11):
            fname = 'segment%s' % i
            seg = order[fname] if fname in order._fields else False
            if seg:
                seg_ids.append(seg.id)
        if seg_ids:
            key = ",".join(str(sid) for sid in sorted(set(seg_ids)))
            vals['analytic_distribution'] = {key: 100.0}
        return vals

    @api.onchange('asset_id')
    def _onchange_asset_id(self):
        if not self.asset_id:
            return
        # Prefer the asset's own linked product; fall back to a category
        # match only if the asset has no product set.
        product = self.asset_id.product_id
        if not product:
            product = self.env['product.product'].search(
                [('is_asset', '=', True),
                 ('asset_category_id', '=', self.asset_id.category_id.id)],
                limit=1,
            )
        if product:
            self.product_id = product

    @api.constrains('price_unit', 'asset_id', 'order_id')
    def _check_monetisation_price(self):
        for line in self:
            order = line.order_id
            if (
                    line.display_type
                    or not order.is_monetisation
                    or order.monetisation_type not in ('sale', 'rental', 'lease')
            ):
                continue
            if line.price_unit <= 0:
                raise ValidationError(_(
                    "Price must be greater than zero "
                    "for %s."
                ) % (line.asset_id.display_name or line.product_id.display_name
                     or line.name))        
