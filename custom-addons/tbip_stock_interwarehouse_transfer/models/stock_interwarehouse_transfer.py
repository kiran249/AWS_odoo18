# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from lxml import etree
import json
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_is_zero

STAGES = ("outgoing", "incoming")


class StockInterwarehouseTransfer(models.Model):
    _name = "stock.interwarehouse.transfer"
    _description = "Inter-Warehouse Transfer"
    _inherit = ["mail.thread", "mail.activity.mixin", 'auth.document.mixin']
    _order = "name desc"

    name = fields.Char(
        default="/",
        readonly=True,
        copy=False,
    )
    warehouse_from_id = fields.Many2one(
    "stock.warehouse",
    string="From Warehouse",
    required=True,
    check_company=True,
    domain=lambda self: [
        ("segment1", "in", self.env.user.allowed_segment1_ids.ids)
    ],
)
    warehouse_to_id = fields.Many2one(
        "stock.warehouse",
        string="To Warehouse",
        required=True,
        check_company=True,
    )
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
    )
    location_id = fields.Many2one(
        "stock.location",
        string="From Location",
        compute="_compute_locations",
        store=True,
        precompute=True,
        readonly=False,
    )
    location_dest_id = fields.Many2one(
        "stock.location",
        string="To Location",
        compute="_compute_locations",
        store=True,
        precompute=True,
        readonly=False,
    )
    scheduled_date = fields.Datetime()
    line_ids = fields.One2many(
        "stock.interwarehouse.transfer.line",
        "transfer_id",
        string="Products",
    )
    picking_ids = fields.One2many(
        "stock.picking",
        "interwarehouse_transfer_id",
        string="Transfers",
        copy=False,
    )
    picking_count = fields.Integer(
        compute="_compute_picking_count",
        string="Transfer Count",
    )
    procurement_group_id = fields.Many2one(
        "procurement.group",
        string="Procurement Group",
        copy=False,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("pending_approval", "Pending Approval"),
            ("approved", "Approved"),
            ("confirmed", "Confirmed"),
            ("in_transit", "In Transit"),
            ("done", "Done"),
            ("cancelled", "Cancelled"),
        ],
        compute="_compute_state",
        store=True,
        default="draft",
    )
    partner_id = fields.Many2one('res.partner', 'Contact')
    user_id = fields.Many2one(
        'res.users', 'Responsible', tracking=True,
        domain=lambda self: [('groups_id', 'in', self.env.ref('stock.group_stock_user').id)],
        default=lambda self: self.env.user, copy=False
    )
    note = fields.Html('Notes')


    segment1 = fields.Many2one('account.analytic.account')
    segment2 = fields.Many2one('account.analytic.account')
    segment3 = fields.Many2one('account.analytic.account')
    segment4 = fields.Many2one('account.analytic.account')
    segment5 = fields.Many2one('account.analytic.account')
    segment6 = fields.Many2one('account.analytic.account')
    segment7 = fields.Many2one('account.analytic.account')
    segment8 = fields.Many2one('account.analytic.account')
    segment9 = fields.Many2one('account.analytic.account')
    segment10 = fields.Many2one('account.analytic.account')
    to_segment1 = fields.Many2one('account.analytic.account')
    to_segment2 = fields.Many2one('account.analytic.account')
    to_segment3 = fields.Many2one('account.analytic.account')
    to_segment4 = fields.Many2one('account.analytic.account')
    to_segment5 = fields.Many2one('account.analytic.account')
    to_segment6 = fields.Many2one('account.analytic.account')
    to_segment7 = fields.Many2one('account.analytic.account')
    to_segment8 = fields.Many2one('account.analytic.account')
    to_segment9 = fields.Many2one('account.analytic.account')
    to_segment10 = fields.Many2one('account.analytic.account')

    allowed_product_ids = fields.Many2many(
        'product.product',
        compute='_compute_allowed_product_ids',
        compute_sudo=True,
    )


    # Transportation Details
    transportation_mode = fields.Selection(
        selection=[
            ("road", "Road"),
            ("air", "Air"),
            ("sea", "Sea"),
            ("rail", "Rail"),
            ("courier", "Courier"),
            ("other", "Other"),
        ],
        string="Transportation Mode",
    )

    transporter_id = fields.Many2one(
        "res.partner",
        string="Transporter / Carrier",
    )

    vehicle_number = fields.Char(
        string="Vehicle Number",
    )

    driver_name = fields.Many2one('res.partner', 'Driver Name')


    driver_contact = fields.Char(
        string="Driver Contact",
    )

    transport_document_number = fields.Char(
        string="Transport Document Number",
    )

    dispatch_date = fields.Datetime(
        string="Dispatch Date",
    )

    expected_delivery_date = fields.Datetime(
        string="Expected Delivery Date",
    )

    transportation_remarks = fields.Text(
        string="Transportation Remarks",
    )

    @api.onchange("warehouse_to_id")
    def _onchange_warehouse_to_id(self):
        for record in self:
            record.partner_id = record.warehouse_to_id.partner_id.id

    @api.depends('warehouse_from_id', 'location_id')
    def _compute_allowed_product_ids(self):
        Quant = self.env['stock.quant'].sudo()
        for rec in self:
            location = rec.location_id or rec.warehouse_from_id.lot_stock_id
            if not location:
                rec.allowed_product_ids = False
                continue
            quants = Quant.search([
                ('location_id', 'child_of', location.id),
                ('quantity', '>', 0),
            ])
            rec.allowed_product_ids = quants.product_id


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
            if not field_name:
                continue
            if field_name.startswith('segment'):
                base_name = field_name
            elif field_name.startswith('to_segment'):
                base_name = field_name[len('to_'):]
            else:
                continue
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', base_name)], limit=1,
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
            node.set('string', plan.name or base_name.capitalize())
            if field_name.startswith('to_segment'):
                node.set(
                    'domain',
                    f"[('plan_id','=',{plan.id}),"
                    f"('block_entries','=',False)]",
                )
            else:
                allowed_field = f'allowed_{base_name}_ids'
                allowed_values = getattr(
                    user, allowed_field, self.env['account.analytic.account'],
                )
                allowed_ids = allowed_values.ids
                if allowed_ids:
                    node.set(
                        'domain',
                        f"[('id','child_of',{allowed_ids}),"
                        f"('id','child_of',warehouse_from_id.{base_name}),"
                        f"('block_entries','=',False)]",
                    )
                else:
                    node.set(
                        'domain',
                        f"[('plan_id','=',{plan.id}),"
                        f"('id','child_of',warehouse_from_id.{base_name}),"
                        f"('block_entries','=',False)]",
                    )
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        return res



    # === COMPUTE METHODS ===

    @api.depends("warehouse_from_id", "warehouse_to_id")
    def _compute_locations(self):
        for rec in self:
            wh_from = rec.warehouse_from_id
            wh_to = rec.warehouse_to_id

            rec.location_id = wh_from.lot_stock_id
            rec.segment1 = wh_from.segment1
            rec.segment2 = wh_from.segment2
            rec.segment3 = wh_from.segment3
            rec.segment4 = wh_from.segment4
            rec.segment5 = wh_from.segment5
            rec.segment6 = wh_from.segment6
            rec.segment7 = wh_from.segment7
            rec.segment8 = wh_from.segment8
            rec.segment9 = wh_from.segment9
            rec.segment10 = wh_from.segment10

            rec.location_dest_id = wh_to.lot_stock_id
            rec.to_segment1 = wh_to.segment1
            rec.to_segment2 = wh_to.segment2
            rec.to_segment3 = wh_to.segment3
            rec.to_segment4 = wh_to.segment4
            rec.to_segment5 = wh_to.segment5
            rec.to_segment6 = wh_to.segment6
            rec.to_segment7 = wh_to.segment7
            rec.to_segment8 = wh_to.segment8
            rec.to_segment9 = wh_to.segment9
            rec.to_segment10 = wh_to.segment10

    @api.depends("picking_ids")
    def _compute_picking_count(self):
        for rec in self:
            rec.picking_count = len(rec.picking_ids)

    @api.depends("picking_ids.state")
    def _compute_state(self):
        for rec in self:
            if not rec.picking_ids:
                rec.state = "draft"
                continue
            non_cancelled = rec.picking_ids.filtered(lambda p: p.state != "cancel")
            if not non_cancelled:
                rec.state = "cancelled"
                continue
            outgoing = non_cancelled.filtered(
                lambda p: p.picking_type_id.code == "outgoing"
            )
            incoming = non_cancelled.filtered(
                lambda p: p.picking_type_id.code == "incoming"
            )
            if incoming and all(p.state == "done" for p in incoming):
                rec.state = "done"
            elif outgoing and all(p.state == "done" for p in outgoing):
                rec.state = "in_transit"
            else:
                rec.state = "confirmed"

    # === CONSTRAINT METHODS ===

    @api.constrains("warehouse_from_id", "warehouse_to_id")
    def _check_same_company(self):
        for rec in self:
            if rec.warehouse_from_id.company_id != rec.warehouse_to_id.company_id:
                raise ValidationError(
                    _("Both warehouses must belong to the same company.")
                )
            if rec.warehouse_from_id == rec.warehouse_to_id:
                raise ValidationError(
                    _("Source and destination warehouse must be different.")
                )

    # === CRUD METHODS ===

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "stock.interwarehouse.transfer"
                )
        return super().create(vals_list)

    # === ACTION METHODS ===

    def action_confirm(self):
        for rec in self:
            if not rec.line_ids:
                raise ValidationError(_("Cannot confirm a transfer without lines."))
            rec._ensure_transit_location()
            rec.warehouse_from_id._ensure_inter_wh_op_types()
            rec.warehouse_to_id._ensure_inter_wh_op_types()
            pickings = rec.sudo()._sync_stage_moves().mapped("picking_id")
            pickings.sudo().write({'user_id': rec.user_id.id})
            rec.message_post(
                body=_(
                    "Transfer confirmed. OUT: %(out)s, IN: %(in_picking)s",
                    out=", ".join(
                        pickings.filtered(
                            lambda p: p.picking_type_id.code == "outgoing"
                        ).mapped("name")
                    ),
                    in_picking=", ".join(
                        pickings.filtered(
                            lambda p: p.picking_type_id.code == "incoming"
                        ).mapped("name")
                    ),
                )
            )

    def action_cancel(self):
        for rec in self:
            cancellable = rec.picking_ids.filtered(
                lambda p: p.state not in ("done", "cancel")
            )
            cancellable.action_cancel()

    def action_view_pickings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [("interwarehouse_transfer_id", "=", self.id)],
            "context": {"group_by": ["picking_type_id"]},
            "name": _("Transfers"),
        }

    # === GETTERS ===

    def _get_stage_qty_to_sync(self, stage, lines):
        """Return ``{line: qty}`` to add to `stage`, negative to remove.

        Resolved per stage, never once for both: the stages diverge as soon as
        one loses quantity the other keeps (a short validation without backorder).
        """
        self.ensure_one()
        lines_qty = {}
        for line in lines:
            qty = line.product_uom_qty - line._get_stage_qty(stage)
            if float_is_zero(qty, precision_rounding=line.product_uom.rounding):
                continue
            line._check_stage_decrease(stage, qty)
            lines_qty[line] = qty
        return lines_qty

    def _get_stage_config(self, stage):
        self.ensure_one()
        transit_loc = self._ensure_transit_location()
        if stage == "outgoing":
            return (
                self.warehouse_from_id.out_inter_wh_type_id,
                self.location_id,
                transit_loc,
            )
        return (
            self.warehouse_to_id.in_inter_wh_type_id,
            transit_loc,
            self.location_dest_id,
        )

    # === BUSINESS METHODS ===

    def _sync_stage_moves(self, lines=None):
        """Reconcile the moves of both stages with the demand of `lines`.

        Root of every move creation, first confirmation included -- with no move
        yet, the quantity to sync is simply the whole demand.
        """
        self.ensure_one()
        lines = self.line_ids if lines is None else lines
        moves = self.env["stock.move"]
        for stage in STAGES:
            moves |= self._create_stage_moves(
                stage, self._get_stage_qty_to_sync(stage, lines)
            )
        if not moves:
            return moves
        lines._link_stage_moves()
        return moves._action_confirm()

    def _create_stage_moves(self, stage, lines_qty):
        self.ensure_one()
        if not lines_qty:
            return self.env["stock.move"]
        group = self._ensure_procurement_group()
        picking_type, location, location_dest = self._get_stage_config(stage)
        return self.env["stock.move"].create(
            [
                line._get_stock_move_vals(
                    picking_type, location, location_dest, group, qty=qty
                )
                for line, qty in lines_qty.items()
            ]
        )

    def _ensure_procurement_group(self):
        self.ensure_one()
        if not self.procurement_group_id:
            self.procurement_group_id = self.env["procurement.group"].create(
                {"name": self.name}
            )
        return self.procurement_group_id

    def _ensure_transit_location(self):
        self.ensure_one()
        transit_loc = self.env['stock.location'].search([
            ('usage', '=', 'transit'),
            ('active', '=', True),
        ], limit=1)
        if not transit_loc:
            raise ValidationError(
                _("No transit location found. Please configure a location with type 'Transit Location'.")
            )
        return transit_loc
