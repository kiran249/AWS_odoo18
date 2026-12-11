import logging
from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    # ------------------------------------------------------------------
    # This is the real trigger for "a payment was made against a
    # vendor bill" - Odoo creates one of these records for every
    # debit-credit reconciliation. Bypassing this in favour of
    # account.move.write() fails because reconciliation updates the
    # bill's amount_residual via invalidate + SQL, not via write.
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        partials = super().create(vals_list)
        try:
            partials._sync_project_assets_from_reconcile()
        except Exception:
            # Never break reconciliation because of our side-effect.
            _logger.exception(
                "[ASSET-SYNC] project asset sync failed on reconcile"
            )
        return partials

    def _sync_project_assets_from_reconcile(self):
        """Find every vendor bill involved in these reconciliations
        and trigger a payments-based asset sync on each project
        analytically tied to those bills.

        A partial reconcile links two account.move.line records
        (debit_move_id and credit_move_id). One side is typically
        the bill line, the other the payment line. We walk both
        sides and keep only lines whose parent move is a vendor
        bill.
        """
        bills = self.env['account.move']
        for partial in self:
            for line in (partial.debit_move_id, partial.credit_move_id):
                if (
                    line
                    and line.move_id.move_type in ('in_invoice', 'in_refund')
                ):
                    bills |= line.move_id
        if not bills:
            return

        projects = bills._get_projects_from_bills()
        _logger.info(
            "[ASSET-SYNC] partial reconcile created; bills=%s projects=%s",
            bills.ids, projects.ids,
        )
        for project in projects:
            if project._should_sync_asset_from_payments():
                # payments_made may be non-stored on some deployments;
                # invalidate the cache so the next read reflects the
                # fresh reconciliation state.
                project.invalidate_recordset(['payments_made'])
                project._sync_asset_from_payments()


class AccountMove(models.Model):
    _inherit = 'account.move'

    show_receipts_label = fields.Boolean(compute="_compute_show_receipts_label")

    @api.depends("payment_state", "contract_id")
    def _compute_show_receipts_label(self):
        Asset = self.env["asset.asset"].sudo()
        for move in self:
            move.show_receipts_label = bool(
                move.payment_state == "paid"
                and move.contract_id
                and Asset.search_count(
                    [("source_purchase_order_id", "=", move.contract_id.id)],
                    limit=1)
            )
    
    def _get_projects_from_bills(self):
        """Resolve which project.project records each vendor bill in
        self affects. A project matches when its `account_id`
        appears in ANY line's `analytic_distribution`.

        analytic_distribution keys can be grouped like "12,45" for
        multi-plan distributions - we split those and match on any
        component id.
        """
        analytic_ids = set()
        for move in self:
            for line in move.line_ids:
                distribution = line.analytic_distribution or {}
                for key in distribution.keys():
                    for part in str(key).split(','):
                        part = part.strip()
                        if part.isdigit():
                            analytic_ids.add(int(part))
        if not analytic_ids:
            return self.env['project.project']
        return self.env['project.project'].search([
            ('account_id', 'in', list(analytic_ids)),
        ])


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def action_post(self):
        res = super().action_post()
        # After posting, walk to reconciled bills and sync their projects.
        affected_moves = self.env['account.move']
        for payment in self:
            # Payment's move is an entry; find bills it reconciled against.
            for line in payment.move_id.line_ids:
                for partial in line.matched_debit_ids | line.matched_credit_ids:
                    other = (
                        partial.debit_move_id
                        if partial.credit_move_id == line
                        else partial.credit_move_id
                    )
                    if other.move_id.move_type in ('in_invoice', 'in_refund'):
                        affected_moves |= other.move_id
        if affected_moves:
            projects = affected_moves._get_projects_from_bills()
            for project in projects:
                if project._should_sync_asset_from_payments():
                    project.invalidate_recordset(['payments_made'])
                    project._sync_asset_from_payments()
        return res


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_post(self):
        res = super().action_post()
        for move in self:
            if move.move_type == 'in_invoice':
                move._update_receipt_assets_acquisition_cost()
        return res

    def _update_receipt_assets_acquisition_cost(self):
        self.ensure_one()
        Asset = self.env['asset.asset'].sudo()

        for line in self.invoice_line_ids:
            product = line.product_id
            po = line.purchase_line_id.order_id if line.purchase_line_id else False
            if not product or not po or line.quantity <= 0:
                continue

            # True per-unit cost from this bill line.
            unit_cost = line.price_total / line.quantity
            billed_qty = int(line.quantity)

            # Fill uncosted assets first (acquisition_cost = 0), oldest first,
            # limited to the billed quantity.
            assets = Asset.search([
                ('source_purchase_order_id', '=', po.id),
                ('product_id', '=', product.id),
                ('acquisition_cost', '=', 0),
            ], order='id', limit=billed_qty)

            for asset in assets:
                asset.write({'acquisition_cost': unit_cost})
        return True


class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    no_funding_agency = fields.Boolean(
        string='No Funding Agency',
        default=False,
        help='When ticked, projects using this account as Funding '
             'Source cannot select a Funding Agency.',
    )        