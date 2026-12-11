from odoo import api, fields, models
from odoo.exceptions import UserError

TREASURY_TYPE_SELECTION = [
    ('central_treasury', 'State Treasury'),
    ('provincial_treasury', 'Provincial Treasury'),
    ('district_treasury', 'District Treasury'),
    ('self_processing', 'Self Processing'),
]

class ChequeBook(models.Model):
    _name = 'cheque.book'
    _description = 'Cheque Book'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Checkbook Name', required=True, default='New', copy=False)
    cheque_reference_no = fields.Char(
        string='Cheque Reference Number'
    )
    bank_account_id = fields.Many2one(comodel_name='res.partner.bank', string='Bank Account', required=True)
    bank_id = fields.Many2one(
        comodel_name='res.bank', string='Bank',
        related='bank_account_id.bank_id', store=True,
    )
    location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Treasury Location',
    )
    creation_date = fields.Date(string='Creation Date', default=fields.Date.context_today)
    company_id = fields.Many2one(comodel_name='res.company', string='Company', default=lambda self: self.env.company)
    product_id = fields.Many2one(
        "product.product", string="Cheque Product", required=True,
        domain=[("is_cheque_product", "=", True)],
    )
    total_leaves = fields.Integer(string='Total Leaves', compute='_compute_leaves', store=True)
    issued_leaves = fields.Integer(string='Issued Leaves', compute='_compute_leaves', store=True)
    available_leaves = fields.Integer(string='Available Leaves', compute='_compute_leaves', store=True)
    leaf_ids = fields.One2many(comodel_name='cheque.leaf', inverse_name='cheque_book_id', string='Cheque Leaves')
    notes = fields.Text(string='Notes')
    leaves_generated = fields.Boolean(default=False, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', tracking=True)
    starting_check_number = fields.Integer(string='Starting Check Number', readonly=True)
    ending_check_number = fields.Integer(string='Ending Check Number', readonly=True)
    picking_id = fields.Many2one(
        "stock.picking", string="Source Receipt", readonly=True, copy=False,
    )
    expected_leaf_count = fields.Integer(string='Number of Leaves', readonly=True)
    completion_picking_count = fields.Integer(compute="_compute_completion_picking_count")
    source_location_id = fields.Many2one(
        "stock.location", string="Source Location", readonly=True,
        help="The location this book was originally received into "
             "(the Receipt's destination) - used as the default source "
             "for auto-generated replenishment transfers, since "
             "location_id reflects the book's CURRENT location, not "
             "where new stock should be drawn from.",
    )

    def write(self, vals):
        # FIN.P06.2: a book cannot go for approval / be approved before its
        # cheque leaves exist.
        if vals.get('state') in ('pending_approval', 'approved'):
            missing = self.filtered(lambda b: not b.leaves_generated)
            if missing:
                raise UserError(
                    "Generate the cheque leaves (serial numbers) of %s before "
                    "submitting or approving it."
                    % ", ".join(missing.mapped('name'))
                )
        return super().write(vals)
    
    def _compute_completion_picking_count(self):
        Picking = self.env["stock.picking"]
        for book in self:
            book.completion_picking_count = Picking.search_count([
                ("move_ids.cheque_book_ids", "in", book.id),
                ("is_cheque_completion", "=", True),
            ])

    def action_view_completion_pickings(self):
        self.ensure_one()
        pickings = self.env["stock.picking"].search([
            ("move_ids.cheque_book_ids", "in", self.id),
            ("is_cheque_completion", "=", True),
        ])
        return {
            "type": "ir.actions.act_window",
            "name": "Completion Transfer",
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [("id", "in", pickings.ids)],
        }

    @api.onchange('starting_check_number')
    def _onchange_starting_check_number(self):
        for book in self:
            if book.starting_check_number and book.expected_leaf_count:
                book.ending_check_number = book.starting_check_number + book.expected_leaf_count - 1

    @api.depends('leaf_ids', 'leaf_ids.cheque_management_id')
    def _compute_leaves(self):
        for book in self:
            total = len(book.leaf_ids)
            issued = len(book.leaf_ids.filtered('cheque_management_id'))
            book.total_leaves = total
            book.issued_leaves = issued
            book.available_leaves = total - issued

    def _check_completion(self):
        for book in self:
            if book.state == 'approved' and book.leaf_ids and all(
                leaf.state != 'draft' for leaf in book.leaf_ids
            ):
                book.state = 'completed'
                book._create_completion_picking()

    def _create_completion_picking(self):
        for book in self:
            consumed_location = self.env.ref(
                "tbip_cheque_management.stock_location_cheque_completed",
                raise_if_not_found=False,
            )
            if not consumed_location or not book.location_id or not book.product_id:
                continue
            picking_type = self.env["stock.picking.type"].search([
                ("code", "=", "internal"),
                ("warehouse_id.company_id", "=", book.company_id.id),
            ], limit=1)
            picking = self.env["stock.picking"].create({
                "picking_type_id": picking_type.id,
                "location_id": book.location_id.id,
                "location_dest_id": consumed_location.id,
                "origin": book.name,
                "is_cheque_completion": True,
            })
            move = self.env["stock.move"].create({
                "name": book.product_id.display_name,
                "picking_id": picking.id,
                "product_id": book.product_id.id,
                "product_uom_qty": 1,
                "product_uom": book.product_id.uom_id.id,
                "location_id": book.location_id.id,
                "location_dest_id": consumed_location.id,
                "cheque_book_ids": [(6, 0, [book.id])],
            })
            
            #picking.action_confirm()
            #picking.with_context(skip_tier_validation=True).button_validate()

    def action_generate_leaf_serials(self):
        Leaf = self.env["cheque.leaf"]
        for book in self:
            if book.state != 'draft':
                raise UserError(
                    "Serials can only be generated/regenerated while %s "
                    "is still in Draft." % book.name
                )
            if not book.starting_check_number or not book.ending_check_number:
                raise UserError("Enter a Starting Check Number before generating.")
            if book.ending_check_number - book.starting_check_number + 1 != book.expected_leaf_count:
                raise UserError(
                    "Range %s to %s covers %s numbers, but this book has "
                    "%s leaves. Adjust the range to match, or leave "
                    "Ending Check Number to auto-fill from Start."
                    % (book.starting_check_number, book.ending_check_number,
                       book.ending_check_number - book.starting_check_number + 1,
                       book.expected_leaf_count)
                )

            # Overlap check (FIN.P06.3) - per bank account: any OTHER book of
            # the same bank account whose leaves or whose entered range fall
            # inside this proposed range.
            conflicting_books = Leaf.search([
                ("cheque_book_id.bank_account_id", "=", book.bank_account_id.id),
                ("cheque_book_id", "!=", book.id),
                ("cheque_number_int", ">=", book.starting_check_number),
                ("cheque_number_int", "<=", book.ending_check_number),
            ]).mapped("cheque_book_id")
            conflicting_books |= self.search([
                ("bank_account_id", "=", book.bank_account_id.id),
                ("id", "!=", book.id),
                ("starting_check_number", ">", 0),
                ("starting_check_number", "<=", book.ending_check_number),
                ("ending_check_number", ">=", book.starting_check_number),
            ])
            if conflicting_books:
                raise UserError(
                    "Serial number range conflicts with existing records: %s"
                    % ", ".join(conflicting_books.mapped("name"))
                )
            
            
            if book.leaves_generated:
                book.leaf_ids.unlink()

            width = max(3, len(str(book.ending_check_number)))
            Leaf.create([
                {
                    "cheque_book_id": book.id,
                    "cheque_number": "%0*d" % (width, n),
                }
                for n in range(book.starting_check_number, book.ending_check_number + 1)
            ])
            book.leaves_generated = True


class ChequeBookLowStock(models.Model):
    _inherit = 'cheque.book'

    @api.model
    def _count_unused_leaves(self, location, product, bank_account):
        """FIN.P06.9: unused leaves at a treasury location for one bank
        account and cheque type / booklet type (product), across all
        approved books - not only one book."""
        return self.env['cheque.leaf'].search_count([
            ('cheque_book_id.location_id', '=', location.id),
            ('cheque_book_id.product_id', '=', product.id),
            ('cheque_book_id.bank_account_id', '=', bank_account.id),
            ('cheque_book_id.state', '=', 'approved'),
            ('state', '=', 'draft'),
        ])

    @api.model
    def _is_low_cheque_stock(self, location, product, bank_account):
        limit = product.warning_cheque_limit
        if not (limit and location and product and bank_account):
            return False
        return self._count_unused_leaves(location, product, bank_account) < limit

    @api.model
    def _cron_check_low_cheque_stock(self):
        """Daily check of every location / product / bank account that holds
        or held cheque books; schedules a To-Do for the location's
        responsible user when unused leaves fall below the limit."""
        groups = self._read_group(
            [('state', 'in', ('approved', 'completed')),
             ('location_id.usage', '=', 'internal')],
            ['location_id', 'product_id', 'bank_account_id'],
        )
        activity_type = self.env.ref('mail.mail_activity_data_todo',
                                     raise_if_not_found=False)
        for location, product, bank_account in groups:
            if not self._is_low_cheque_stock(location, product, bank_account):
                continue
            user = location.responsible_user_id
            if not user:
                continue
            book = self.search([
                ('location_id', '=', location.id),
                ('product_id', '=', product.id),
                ('bank_account_id', '=', bank_account.id),
            ], order='id desc', limit=1)
            summary = "Low cheque stock: %s / %s at %s" % (
                product.display_name, bank_account.display_name,
                location.display_name)
            already = self.env['mail.activity'].search_count([
                ('res_model', '=', 'cheque.book'),
                ('res_id', '=', book.id),
                ('summary', '=', summary),
            ])
            if already:
                continue
            count = self._count_unused_leaves(location, product, bank_account)
            book.activity_schedule(
                activity_type_id=activity_type.id if activity_type else False,
                summary=summary,
                note="Only %s unused cheque leaves left (limit %s). Please "
                     "request cheque books by internal transfer or purchase."
                     % (count, product.warning_cheque_limit),
                user_id=user.id,
            )


class ChequeLeaf(models.Model):
    _name = 'cheque.leaf'
    _description = 'Cheque Leaf'
    _rec_name = 'cheque_number'

    cheque_book_id = fields.Many2one(
        comodel_name='cheque.book', string='Cheque Book',
        required=True, ondelete='cascade',
    )
    serial_number = fields.Char(string='Serial Number')
    cheque_number = fields.Char(string='Cheque Number', readonly=True)
    cheque_management_id = fields.Many2one(
        comodel_name='cheque.management', string='Cheque Management',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('issued', 'Issued'),
            ('cleared', 'Cleared'),
            ('bounced', 'Bounced'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
    )

    cheque_number_int = fields.Integer(string="Cheque Number (numeric)", compute="_compute_cheque_number_int", store=True)

    @api.depends("cheque_number")
    def _compute_cheque_number_int(self):
        for leaf in self:
            leaf.cheque_number_int = int(leaf.cheque_number) if leaf.cheque_number and leaf.cheque_number.isdigit() else 0
