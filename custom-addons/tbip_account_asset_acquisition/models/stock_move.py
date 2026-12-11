from odoo import _, api, fields, models
from odoo.tools import html2plaintext 


class StockMove(models.Model):
    _inherit = 'stock.move'

    # ------------------------------------------------------------------
    # Link from a validated move to the asset.asset records it
    # produced. Defined as a many-to-many on the move only - no
    # reverse field is added to asset.asset (per the explicit
    # constraint of not touching the asset registry model).
    #
    # The presence of records here is also the idempotency guard: if
    # a picking is re-validated (e.g. after a partial return), moves
    # that already produced assets are skipped.
    # ------------------------------------------------------------------
    asset_registry_ids = fields.Many2many(
        'asset.asset',
        'tbip_stock_move_asset_registry_rel',
        'move_id',
        'asset_id',
        string='Generated Assets',
        copy=False,
    )
    asset_registry_count = fields.Integer(
        compute='_compute_asset_registry_count',
        string='Generated Asset Count',
    )
    asset_share_qty = fields.Float(
        compute='_compute_asset_share_qty',
        string='Quantity per Asset',
        digits='Product Unit of Measure',
        help='Portion of this move\'s received quantity represented '
             'by each generated asset. When a fixed-asset line is '
             'fanned out (one asset per unit), this is 1. When a '
             'line collapses to a single asset (non-fixed), this is '
             'the full move quantity.',
    )

    purchase_order_id = fields.Many2one(
        'purchase.order',
        related='purchase_line_id.order_id',
        string='Purchase Order',
        store=False,
        readonly=True,
        help='Source purchase order for this move, when the receipt '
             'came from a PO. Displayed in the asset registry\'s '
             'Products tab so the officer can trace each generated '
             'asset back to the originating PO reference.',
    )

    @api.depends('asset_registry_ids')
    def _compute_asset_registry_count(self):
        for move in self:
            move.asset_registry_count = len(move.asset_registry_ids)

    @api.depends(
        'asset_registry_ids', 'quantity', 'product_uom_qty',
    )
    def _compute_asset_share_qty(self):
        for move in self:
            count = len(move.asset_registry_ids)
            total_qty = move.quantity or move.product_uom_qty or 0.0
            move.asset_share_qty = (
                total_qty / count if count > 0 else total_qty
            )

    # ------------------------------------------------------------------
    # Creation entry point - called per move from the picking hook.
    # ------------------------------------------------------------------
    def _create_asset_registry_records(self):
        """Create asset.asset records for this move according to the
        product's `is_fixed_asset` flag and distribute the line cost
        across them. Returns the created recordset (possibly empty).

        Fan-out:
          - product.is_fixed_asset == True  -> one asset per unit
          - product.is_fixed_asset == False -> one asset for the line

        Cost:
          The line total is computed once (from PO subtotal when
          available) and distributed evenly with a cent-safe
          remainder on the last asset, so the sum of the created
          assets' acquisition costs equals the line total exactly.

        Guards:
          - move must be done
          - product must exist and must have an asset_category_id
            (still required - the category configures accounting)
          - move must not have already produced assets (idempotency)
        """
        self.ensure_one()
        Asset = self.env['asset.asset']
        if self.state != 'done':
            return Asset
        if self.asset_registry_ids:
            return Asset  # already generated - do not duplicate
        product = self.product_id
        if not product:
            return Asset
        category = product.asset_category_id
        if not category:
            return Asset

        qty = self.quantity or self.product_uom_qty or 0.0

        if product.is_asset:
            count = max(int(qty), 1)
        else:
            count = 1

        # Assets are created with zero acquisition cost at receipt time.
        # The real cost is set later, when the vendor bill is confirmed
        # (see account.move._update_receipt_assets_acquisition_cost),
        # distributed across the billed quantity.
        base_vals = self._prepare_asset_vals(category, 0.0)
        create_vals = [dict(base_vals) for _ in range(count)]
        assets = Asset.sudo().create(create_vals)
        self.asset_registry_ids = [(6, 0, assets.ids)]
        if assets:
            self.picking_id.message_post(
                body=_(
                    'Created %(count)s asset registry record(s) for '
                    'product %(product)s (fixed asset: %(flag)s). '
                    'Acquisition cost pending vendor bill confirmation.',
                    count=len(assets),
                    product=product.display_name,
                    flag=_('Yes') if product.is_asset else _('No'),
                )
            )

    # ------------------------------------------------------------------
    # Value preparation - defensively checks each field exists on
    # asset.asset before writing, so segments and any other add-on
    # fields propagate only when they are actually present in the
    # deployed asset model.
    # ------------------------------------------------------------------
    def _prepare_asset_vals(self, category, cost):
        self.ensure_one()
        Asset = self.env['asset.asset']
        asset_fields = Asset._fields
        picking = self.picking_id
        product = self.product_id

        vals = {
            'name': product.display_name,
            'category_id': category.id,
            'acquisition_cost': cost,
        }

        # Product link - use the base asset.asset product_id field so
        # the asset is tied to its product (replaces the old
        # source-move "Fixed Asset" tab as the primary linkage).
        if product and 'product_id' in asset_fields:
            vals['product_id'] = product.id

        # Provenance references - receipt (picking) and the PO the
        # move line came from, when available.
        if picking and 'source_receipt_id' in asset_fields:
            vals['source_receipt_id'] = picking.id
        po_line = getattr(self, 'purchase_line_id', False)
        if (
                po_line
                and po_line.order_id
                and 'source_purchase_order_id' in asset_fields
        ):
            vals['source_purchase_order_id'] = po_line.order_id.id

        if po_line and 'notes' in asset_fields:
            # PO line "Enter a description" text. po_line.name holds
            # "<product display name>\n<description>", so strip the
            # product name prefix and keep only the typed description.
            line_desc = (po_line.name or '').strip()
            prod_name = (product.display_name or '').strip()
            if prod_name and line_desc.startswith(prod_name):
                line_desc = line_desc[len(prod_name):].strip()
            if line_desc:
                vals['notes'] = line_desc
        # Vendor - unchanged, from picking / PO partner
        partner = picking.partner_id
        if not partner and 'purchase_id' in picking._fields:
            po = picking.purchase_id
            if po:
                partner = po.partner_id
        if partner and 'partner_id' in asset_fields:
            vals['partner_id'] = partner.id

        # Dates - unchanged
        date_done = (
            picking.date_done.date() if picking.date_done
            else fields.Date.context_today(self)
        )
        if 'acquisition_date' in asset_fields:
            vals['acquisition_date'] = date_done
        if 'in_service_date' in asset_fields:
            vals['in_service_date'] = date_done

        # Company - unchanged
        if 'company_id' in asset_fields:
            vals['company_id'] = (
                picking.company_id.id
                if picking.company_id else self.env.company.id
            )

        # Segments - now sourced from the PO line's analytic
        # distribution (per-line accuracy) rather than the picking
        # header. Skipped silently when no PO line is linked
        # (transfers, manual receipts).
        segment_vals = self._resolve_segments_from_po_line(asset_fields)
        vals.update(segment_vals)

        if 'source' in asset_fields:
            po = po_line.order_id if po_line else False
            if po and po.document_type == 'contract':
                vals['source'] = 'contract'
            else:
                vals['source'] = 'purchase_order'
            # vals['source'] = 'procurement'

        # if 'acquisition_method_id' in asset_fields:
        #     method = self.env['acquisition.method'].search(
        #         [('type', '=', 'purchase')], limit=1
        #     )
        #     if method:
        #         vals['acquisition_method_id'] = method.id

        return vals

    def _resolve_segments_from_po_line(self, asset_fields):
        """Map this move's PO-line analytic_distribution into
        segment{N} field values suitable for writing to asset.asset.

        Each analytic account is looked up via its plan, and the
        plan's `segments` char tells us which segment slot to land
        it on ('segment1' .. 'segment10'). When multiple accounts
        fall on the same slot, the one with the highest percentage
        wins (lowest analytic account id as tiebreaker).

        Returns a dict {'segmentN': account_id, ...} containing only
        slots that (a) exist on asset.asset AND (b) resolved to a
        real account. Missing PO line, empty distribution, or
        unresolvable accounts all quietly return {}.
        """
        self.ensure_one()
        po_line = getattr(self, 'purchase_line_id', False)
        if not po_line:
            return {}
        distribution = getattr(po_line, 'analytic_distribution', False) or {}
        if not distribution:
            return {}

        # Flatten the distribution: keys may be "12,45" for grouped
        # accounts, so split them out into (account_id, percentage)
        # pairs. Percentage is repeated for each id in a group -
        # accurate enough for the "highest share wins" tiebreak.
        Analytic = self.env['account.analytic.account']
        candidates = []  # list of (account_id, percentage)
        for key, percentage in distribution.items():
            for part in str(key).split(','):
                part = part.strip()
                if part.isdigit():
                    candidates.append((int(part), float(percentage or 0.0)))
        if not candidates:
            return {}

        accounts = Analytic.browse([c[0] for c in candidates]).exists()
        pct_by_id = {c[0]: c[1] for c in candidates}

        # Group by segment slot; keep the winner per slot.
        winners = {}  # slot -> (account_id, pct)
        for account in accounts:
            plan = account.plan_id
            # plan.segments is the target slot char like 'segment3'.
            slot = getattr(plan, 'segments', False) or (
                getattr(plan.root_plan_id, 'segments', False)
                if 'root_plan_id' in plan._fields else False
            )
            if not slot or slot not in asset_fields:
                continue
            pct = pct_by_id.get(account.id, 0.0)
            current = winners.get(slot)
            if (
                    current is None
                    or pct > current[1]
                    or (pct == current[1] and account.id < current[0])
            ):
                winners[slot] = (account.id, pct)

        return {slot: aid for slot, (aid, _pct) in winners.items()}

    def _get_line_total_cost(self):
        """Total value of this move line for asset capitalisation.

        Preference order:
          1. PO line's price_subtotal (net of discounts, before tax)
             when the receipt came from a purchase order.
          2. PO line's price_unit * product_qty as a fallback if
             price_subtotal is somehow zero.
          3. product.standard_price * received qty when no PO is
             linked (transfer, manual receipt, etc.).

        Returning the LINE TOTAL - not a unit cost - so downstream
        code can split it evenly across N assets when the product
        is a fixed asset. This ensures the sum of asset acquisition
        costs reconciles with the procurement line value regardless
        of quantity.
        """
        self.ensure_one()
        po_line = getattr(self, 'purchase_line_id', False)
        if po_line:
            subtotal = po_line.price_total or 0.0
            if subtotal:
                return subtotal
            unit = po_line.price_unit or 0.0
            qty = po_line.product_qty or 0.0
            return unit * qty
        qty = self.quantity or self.product_uom_qty or 0.0
        return (self.product_id.standard_price or 0.0) * qty

    def _split_cost(self, total, count):
        """Split `total` evenly across `count` assets using the
        company currency's rounding, and put the residual on the
        last asset so the sum reconciles exactly. Returns a list of
        floats of length `count`.

        Example: total=1000.00, count=3, currency rounding=0.01
                 -> [333.33, 333.33, 333.34]
        """
        self.ensure_one()
        if count <= 0:
            return []
        currency = (
            self.company_id.currency_id
            if self.company_id else self.env.company.currency_id
        )
        if count == 1:
            return [currency.round(total)]
        share = currency.round(total / count)
        splits = [share] * (count - 1)
        splits.append(currency.round(total - share * (count - 1)))
        return splits