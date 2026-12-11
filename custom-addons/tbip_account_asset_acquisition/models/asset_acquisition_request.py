import json

from lxml import etree

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class AssetAcquisitionRequest(models.Model):
    _name = 'asset.acquisition.request'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'auth.document.mixin']
    _description = 'Asset Acquisition Request'
    _order = 'id desc'
    _rec_name = 'name'

    # ---- Header / workflow ----
    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True,
        default=lambda self: _('New'), tracking=True,
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string='Status', default='draft', required=True,
        index=True, copy=False, tracking=True,
    )
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company, required=True,
    )
    currency_id = fields.Many2one(
        related='company_id.currency_id', readonly=True,
    )

    # ---- Source ----
    source = fields.Selection(
        [
            ('manual', 'Manual'),
            ('state_system', 'State Asset System'),
        ],
        default='manual', required=True, tracking=True,
    )
    source_reference = fields.Char(
        help='Originating document reference (PO, project, import batch).',
    )

    # ---- Header asset attributes ----
    category_id = fields.Many2one(
        'asset.category', string='Asset Category', required=True, tracking=True,
        help='Drives the product domain on the lines: only is_asset products '
             'in this category can be added.',
    )
    classification_id = fields.Many2one(
        'asset.classification',
        related='category_id.classification_id',
        string='Classification', readonly=True,
    )
    acquisition_method_id = fields.Many2one(
        'acquisition.method', string='Acquisition Method', required=True,
        domain=[('method_type', '!=', 'purchase')],
    )
    method_type = fields.Char(
        related='acquisition_method_id.method_type', store=True,
    )
    partner_id = fields.Many2one(
        'res.partner', string='Vendor / Donor', tracking=True,
        domain=[('state', '=', 'approved')],
    )
    segment1 = fields.Many2one(
        'account.analytic.account', string='Organisation', tracking=True,
        required=True,
        help='Segment 1 (Organisation) carried onto the created assets.',
    )
    segment2 = fields.Many2one('account.analytic.account', string='Segment 2')
    segment3 = fields.Many2one('account.analytic.account', string='Segment 3')
    segment4 = fields.Many2one('account.analytic.account', string='Segment 4')
    segment5 = fields.Many2one('account.analytic.account', string='Segment 5')
    segment6 = fields.Many2one('account.analytic.account', string='Segment 6')
    segment7 = fields.Many2one('account.analytic.account', string='Segment 7')
    segment8 = fields.Many2one('account.analytic.account', string='Segment 8')
    segment9 = fields.Many2one('account.analytic.account', string='Segment 9')
    segment10 = fields.Many2one(
        'account.analytic.account', string='Segment 10')
    acquisition_date = fields.Date(
        default=fields.Date.context_today, required=True,
    )
    in_service_date = fields.Date(default=fields.Date.context_today)
    description = fields.Text()

    @api.constrains('acquisition_date', 'in_service_date')
    def _check_service_after_acquisition(self):
        for rec in self:
            if (rec.acquisition_date and rec.in_service_date
                    and rec.in_service_date < rec.acquisition_date):
                raise ValidationError(_(
                    'Service date cannot be earlier than the acquisition date.'
                ))

    # ---- Location (administrative geo hierarchy) ----
    geo_plan_id = fields.Many2one(
        'account.analytic.plan', compute='_compute_geo_plan',
        string='Geo Plan',
    )
    province_id = fields.Many2one(
        'account.analytic.account', string='Province')
    district_id = fields.Many2one(
        'account.analytic.account', string='District')
    sub_district_id = fields.Many2one(
        'account.analytic.account', string='Sub-district')
    village_id = fields.Many2one(
        'account.analytic.account', string='Village')

    # ---- Product lines (one asset per unit on approval) ----
    line_ids = fields.One2many(
        'asset.acquisition.request.line', 'request_id',
        string='Products', copy=True,
    )
    asset_count = fields.Integer(
        compute='_compute_asset_count', string='Assets Created',
    )

    # ---- Category-specific detail fields ----
    # Mirrors the detail profile driven by the selected category, so the
    # data is captured at request time and copied onto every asset created
    # on approval. Kept in sync with the same fields on asset.asset.
    detail_type = fields.Selection(
        related='category_id.detail_type',
        string="Detail Profile", store=True, readonly=True,
    )

    # Building
    building_description = fields.Text(string="Description")
    building_address = fields.Text(string="Full Address")
    building_size = fields.Float(string="Size (m2)", digits=(16, 2))
    building_number_of_floors = fields.Integer(string="Number of Floors")

    # Equipment
    equipment_description = fields.Text(string="Description")
    equipment_make = fields.Char(string="Make")
    equipment_model = fields.Char(string="Model")

    # Vehicles
    vehicle_category = fields.Selection([
        ('car', "Car"),
        ('bus', "Bus"),
        ('truck', "Truck"),
    ], string="Vehicle Category")
    vehicle_make = fields.Char(string="Make")
    vehicle_model = fields.Char(string="Model")
    vehicle_plate_number = fields.Char(string="Plate Number")

    # Computers / Laptops
    computer_description = fields.Text(string="Description")
    computer_make = fields.Char(string="Make")
    computer_model = fields.Char(string="Model")
    computer_ownership_details = fields.Char(string="Ownership Details")

    # Land
    land_value = fields.Monetary(
        string="Value", currency_field='currency_id')
    land_address = fields.Text(string="Full Address")
    land_use_description = fields.Text(string="Use Description")

    # Heritage Assets
    heritage_description = fields.Text(string="Description")
    heritage_location = fields.Char(string="Location")
    heritage_condition = fields.Selection([
        ('excellent', "Excellent"),
        ('good', "Good"),
        ('fair', "Fair"),
        ('poor', "Poor"),
    ], string="Condition")
    heritage_custodian_department = fields.Char(
        string="Custodian Department")
    heritage_legal_basis = fields.Text(string="Legal Basis")

    # Software Licenses
    software_license_name = fields.Char(string="License Name")
    software_license_vendor = fields.Many2one(
        'res.partner', string="Vendor")
    software_license_version = fields.Char(string="Version")
    software_license_seats = fields.Integer(string="Number of Seats")
    software_license_key_reference = fields.Char(string="Key Reference")
    software_license_expiry_date = fields.Date(string="Expiry Date")
    software_license_acquisition_cost = fields.Monetary(
        string="Acquisition Cost", currency_field='currency_id')

    # Spectrum & Frequency Rights
    spectrum_band = fields.Char(string="Spectrum Band")
    spectrum_frequency_range = fields.Char(string="Frequency Range")
    spectrum_license_number = fields.Char(string="License Number")
    spectrum_issuing_authority = fields.Char(string="Issuing Authority")
    spectrum_license_period = fields.Char(string="License Period")
    spectrum_assigned_cost = fields.Monetary(
        string="Assigned Cost", currency_field='currency_id')
    warranty_details = fields.Char(string="Warranty Details")
    

    # Field groups per detail_type, reused when copying onto the asset.
    _DETAIL_FIELDS = {
        'building': [
            'building_description', 'building_address',
            'building_size', 'building_number_of_floors',
        ],
        'equipment': [
            'equipment_description', 'equipment_make', 'equipment_model',
        ],
        'vehicle': [
            'vehicle_category', 'vehicle_make', 'vehicle_model',
            'vehicle_plate_number',
        ],
        'computer': [
            'computer_description', 'computer_make', 'computer_model',
            'computer_ownership_details',
        ],
        'land': [
            'land_value', 'land_address', 'land_use_description',
        ],
        'heritage': [
            'heritage_description', 'heritage_location',
            'heritage_condition', 'heritage_custodian_department',
            'heritage_legal_basis',
        ],
        'software_license': [
            'software_license_name', 'software_license_vendor',
            'software_license_version', 'software_license_seats',
            'software_license_key_reference',
            'software_license_expiry_date',
            'software_license_acquisition_cost',
        ],
        'spectrum_right': [
            'spectrum_band', 'spectrum_frequency_range',
            'spectrum_license_number', 'spectrum_issuing_authority',
            'spectrum_license_period', 'spectrum_assigned_cost',
        ],
    }

    def _compute_asset_count(self):
        for rec in self:
            rec.asset_count = sum(rec.line_ids.mapped('asset_count'))

    def action_view_assets(self):
        """Open only the assets created by this request."""
        self.ensure_one()
        asset_ids = self.line_ids.mapped('asset_ids').ids
        return {
            'type': 'ir.actions.act_window',
            'name': _('Assets'),
            'res_model': 'asset.asset',
            'view_mode': 'list,form',
            'domain': [('id', 'in', asset_ids)],
        }

    # ---- User default organisation (segment1) ----
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'segment1' in fields_list and not res.get('segment1'):
            user = self.env.user
            org = user.segment1_id
            if org and not org.block_entries:
                allowed = user.allowed_segment1_ids
                if not allowed or org.id in self.env[
                        'account.analytic.account'].search(
                        [('id', 'child_of', allowed.ids)]).ids:
                    res['segment1'] = org.id
        return res

    # ---- Geo plan ----
    def _compute_geo_plan(self):
        company = self.env.company
        plan = getattr(company, 'project_geo_plan_id', False)
        for rec in self:
            rec.geo_plan_id = plan

    # ---- Sequence ----
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'asset.acquisition.request'
                ) or _('New')
        return super().create(vals_list)

    # ---- Validation before submit ----
    def action_validate_details(self):
        for rec in self:
            missing = []
            if not rec.category_id:
                missing.append(_('Asset Category'))
            if not rec.acquisition_method_id:
                missing.append(_('Acquisition Method'))
            if not rec.line_ids:
                missing.append(_('At least one product line'))
            if missing:
                raise UserError(_(
                    'Please complete the following before submitting: %s'
                ) % ', '.join(missing))
            threshold = rec.company_id.asset_capitalisation_threshold or 0.0
            for line in rec.line_ids:
                if line.quantity <= 0:
                    raise UserError(_(
                        'Quantity must be greater than zero for %s.'
                    ) % (line.product_id.display_name or _('a line')))
                if line.unit_cost <= 0:
                    raise UserError(_(
                        'Unit cost must be greater than zero for %s.'
                    ) % (line.product_id.display_name or _('a line')))
                # Cost must meet the company capitalisation threshold.
                if threshold and line.unit_cost < threshold:
                    raise UserError(_(
                        'Unit cost for %(product)s (%(cost)s) is below the '
                        'capitalisation threshold of %(threshold)s.'
                    ) % {
                        'product': line.product_id.display_name or _('a line'),
                        'cost': line.unit_cost,
                        'threshold': threshold,
                    })
            # Category-specific detail fields must be filled for the
            # request's detail profile before it can be submitted.
            detail_fields = rec._DETAIL_FIELDS.get(rec.detail_type or '', [])
            missing_details = [
                rec._fields[f].string
                for f in detail_fields
                if not rec[f]
            ]
            if missing_details:
                raise UserError(_(
                    'Please complete the Category Details before '
                    'submitting: %s'
                ) % ', '.join(missing_details))
        return True

    # ---- Workflow actions ----
    def action_approve(self):
        for rec in self:
            if rec.state != 'approved':
                rec.sudo().write({'state': 'approved'})
                rec._create_assets()
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ['approved', 'pending_approval']:
                raise UserError(_(
                    "Only requests in 'Approved' or 'Pending Approval' "
                    "state can be reset to draft."
                ))
            rec.sudo().write({'state': 'draft'})
        return True

    # ---- Asset creation on approval (one asset per unit) ----
    def _prepare_asset_vals(self, line):
        """Map a line onto asset.asset vals. Cash-basis: no posting."""
        self.ensure_one()
        vals = {
            'name': line.product_id.display_name,
            'category_id': self.category_id.id,
            'product_id': line.product_id.id,
            'partner_id': self.partner_id.id or False,
            'acquisition_cost': line.unit_cost,
            'acquisition_date': self.acquisition_date,
            'in_service_date': self.in_service_date or self.acquisition_date,
            'acquisition_request_id': self.id,
        }
        asset_fields = self.env['asset.asset']._fields

        # Seed depreciation parameters from the selected category.
        # asset.asset._onchange_category only fires in the form view,
        # so it must be passed explicitly on programmatic create.
        cat = self.category_id
        if cat:
            dep_vals = {
                'method': cat.method,
                'useful_life_months': cat.useful_life_months,
                'declining_factor': cat.declining_factor,
                'prorate_first_period': cat.prorate_first_period,
                'prorata_mode': cat.prorata_mode,
                'post_journals': cat.post_journals,
                'salvage_value': (cat.salvage_rate or 0.0)
                                 * (line.unit_cost or 0.0),
            }
            vals.update({
                k: v for k, v in dep_vals.items() if k in asset_fields
            })

        # Carry source and acquisition method from the request.
        if 'source' in asset_fields:
            vals['source'] = self.source
        if 'acquisition_method_id' in asset_fields \
                and self.acquisition_method_id:
            vals['acquisition_method_id'] = self.acquisition_method_id.id
        # Carry all segments 1-10.
        for i in range(1, 11):
            fname = f'segment{i}'
            if fname in asset_fields and getattr(self, fname, False):
                vals[fname] = getattr(self, fname).id
        # Carry location fields.
        for fname in ('province_id', 'district_id', 'sub_district_id',
                      'village_id'):
            if fname in asset_fields and getattr(self, fname, False):
                vals[fname] = getattr(self, fname).id
        # Carry the category-specific detail fields for the request's
        # detail_type onto the asset (same field names on both models).
        detail_fields = self._DETAIL_FIELDS.get(self.detail_type or '', [])
        for fname in detail_fields:
            if fname not in asset_fields:
                continue
            value = self[fname]
            field = self._fields[fname]
            if field.type == 'many2one':
                vals[fname] = value.id if value else False
            else:
                vals[fname] = value
        return vals

    def _create_assets(self):
        """Create one asset.asset per unit of each line, on approval."""
        Asset = self.env['asset.asset'].sudo()
        for rec in self:
            for line in rec.line_ids:
                if line.asset_ids:
                    continue
                base_vals = rec._prepare_asset_vals(line)
                created = Asset
                for _i in range(int(line.quantity)):
                    asset = Asset.create(dict(base_vals))
                    created |= asset
                    # Activation posts the acquisition journal entry. Only
                    # do this for sources that should generate accounting:
                    # 'manual' and 'state_system'. Other sources (e.g.
                    # procurement, project) are capitalised through their
                    # own upstream flow and must NOT post a second entry.
                    if rec.source in ('manual', 'state_system'):
                        asset.action_compute_schedule()
                        asset.action_activate()
                line.asset_ids = [(6, 0, created.ids)]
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


class AssetAcquisitionRequestLine(models.Model):
    _name = 'asset.acquisition.request.line'
    _description = 'Asset Acquisition Request Line'

    request_id = fields.Many2one(
        'asset.acquisition.request', string='Request',
        required=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='request_id.company_id', store=True,
    )
    currency_id = fields.Many2one(
        related='request_id.currency_id', readonly=True,
    )
    category_id = fields.Many2one(
        related='request_id.category_id', store=True, readonly=True,
    )
    product_id = fields.Many2one(
        'product.product', string='Product', required=True,
        help='Only products flagged as assets and belonging to the '
             'request category are selectable.',
    )
    quantity = fields.Integer(default=1, required=True)
    unit_cost = fields.Monetary(string='Unit Cost', required=True)
    subtotal = fields.Monetary(
        compute='_compute_subtotal', string='Subtotal', store=True,
    )

    asset_ids = fields.Many2many(
        'asset.asset', string='Created Assets', copy=False, readonly=True,
    )
    asset_count = fields.Integer(compute='_compute_asset_count')

    @api.depends('quantity', 'unit_cost')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = (line.quantity or 0) * (line.unit_cost or 0.0)

    def _compute_asset_count(self):
        for line in self:
            line.asset_count = len(line.asset_ids)

    @api.onchange('product_id')
    def _onchange_product_defaults(self):
        if self.product_id and not self.unit_cost:
            self.unit_cost = self.product_id.standard_price

    def action_view_assets(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Created Assets'),
            'res_model': 'asset.asset',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.asset_ids.ids)],
        }