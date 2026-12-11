from odoo import models, fields, api, _
from odoo.exceptions import UserError,ValidationError
from collections import defaultdict
from lxml import etree
import json


class BudgetCeilingTier2(models.Model):
    _name = 'budget.ceiling.tier2'
    _description = 'Budget Ceiling Tier 2'
    _inherit = ['mail.thread', 'mail.activity.mixin','auth.document.mixin','statusbar.time.mixin']

    name = fields.Char(string="Name", required=True, copy=False, default="New")
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string="Fiscal Year",
        required=True,
        tracking=True
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved')
    ], default='draft', tracking=True)
    tier1_id = fields.Many2one(
        'budget.ceiling.tier1',
        string="Tier 1",
        
        tracking=True
    )
    line_ids = fields.One2many(
        'budget.ceiling.tier2.line',
        'tier2_id',
        string="Tier 2 Lines"
    )
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        required=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True
    )

    segment1 = fields.Many2one(
        'account.analytic.account',      
        # required=True
    )

    ceiling_type = fields.Selection([
        ('tax', 'Tax'),
        ('non_tax', 'Non-Tax'),
        ('technical_revenue', 'Technical Revenue'),
        ('centrally_managed', 'Centrally Managed Revenues'),
        ('recurrent_expenditure', 'Recurrent Expenditure'),
        ('capital_expenditure', 'Capital Expenditure'),
        ('technical_expenditure', 'Technical Expenditure'),
        ('centrally_managed_expenses', 'Centrally Managed Expenses'),
    ], string="Ceiling Type - Config")

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
        required=True
    )
    ceiling_type_option = fields.Selection(related='budget_ceiling_type_id.type', string="Ceiling Type - Derived", store=True)

    show_segment1 = fields.Boolean(
        compute='_compute_show_segment1',
        string="Show Segment 1",
    )
    segment1_domain = fields.Char(
        compute='_compute_segment1_domain',
        string="Segment 1 Domain",
    )

    
    @api.constrains('fiscal_year_id', 'budget_ceiling_type_id')
    def _check_budget_circular_approved(self):
        for rec in self:
            if not rec.fiscal_year_id:
                continue
            ctype = 'capital' if rec.ceiling_type_option == 'capital_expenditure' else 'recurrent'
            self.env['budget.circular']._check_circular_approved(rec.fiscal_year_id, ctype)
    
    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_circular_check(self):
        try:
            self._check_budget_circular_approved()
        except ValidationError as e:
            return {'warning': {'title': _("Budget Circular"), 'message': e.args[0]}}
    
    
    @api.depends('ceiling_type_option')
    def _compute_segment1_domain(self):
        revenue_types = ('tax', 'non_tax', 'centrally_managed', 'technical_revenue',
                         'extra_budgetary_funds', 'extra_budgetary_funds_revenue')
        expenditure_types = ('capital_expenditure', 'recurrent_expenditure',
                             'centrally_managed_expenses')
        allowed = self.env.user.allowed_segment1_ids.ids
        for rec in self:
            base = [('block_entries', '=', False)]
            if allowed:
                base.append(('id', 'child_of', allowed))
            if rec.ceiling_type_option in revenue_types:
                base.append(('revenue_tier_type_id.tier', '=', 1))
            elif rec.ceiling_type_option in expenditure_types:
                base.append(('tier_type_id.tier', '=', 1))
            else:
                base += ['|', ('revenue_tier_type_id.tier', '=', 1),
                            ('tier_type_id.tier', '=', 1)]
            rec.segment1_domain = str(base)

    @api.depends('ceiling_type_option')
    def _compute_show_segment1(self):
        segment1_types = (
            'tax', 'non_tax', 'centrally_managed', 'technical_revenue',
            'extra_budgetary_funds', 'extra_budgetary_funds_revenue',
            'capital_expenditure', 'recurrent_expenditure',
            'centrally_managed_expenses',
        )
        for rec in self:
            rec.show_segment1 = rec.ceiling_type_option in segment1_types

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('budget.ceiling.tier2') or 'New'
        return super().create(vals_list)


   
    def action_fetch_accounts_from_tier1(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise UserError(_("Please select a Fiscal Year."))

        if not self.segment1:
            raise UserError(_("Please select a Segment1 (Organization)."))

        if not self.budget_ceiling_type_id:
            raise UserError(_("Please select a Ceiling Type."))

        target_type = self.budget_ceiling_type_id.type
        if not target_type:
            raise UserError(_("The selected Ceiling Type has no 'type' value configured."))

        self.line_ids.unlink()

        tier1_records = self.env['budget.ceiling.tier1'].search([
            ('fiscal_year_id', '=', self.fiscal_year_id.id),
            ('budget_ceiling_type_id.type', '=', target_type),
        ])

        if not tier1_records:
            raise UserError(_("No Tier 1 records found for the selected Fiscal Year and Ceiling Type."))

        tier1_details = self.env['budget.ceiling.tier1.detail'].search([
            ('tier1_line_id.tier1_id', 'in', tier1_records.ids),
            ('segment1', '=', self.segment1.id),
        ])

        if not tier1_details:
            raise UserError(_(
                "No account details found for the selected Segment1 in the given Fiscal Year and Ceiling Type."
            ))

        aggregation = defaultdict(lambda: {
            'current': 0.0,
            'plus_1': 0.0,
            'plus_2': 0.0,
        })

        for detail in tier1_details:
            for account_line in detail.account_detail_ids:
                if not account_line.account_id:
                    continue

                account_id = account_line.account_id.id
                year_type = detail.year_type or 'current'
                amount = account_line.planned_amount or 0.0

                if year_type in aggregation[account_id]:
                    aggregation[account_id][year_type] += amount

        vals_list = []
        for account_id, amounts in aggregation.items():
            vals_list.append({
                'tier2_id': self.id,
                'segment1': self.segment1.id,
                'account_id': account_id,
                'budget_ceiling_type_id': self.budget_ceiling_type_id.id,
                'proposed_amount': amounts['current'],
                'proposed_amount_fy1': amounts['plus_1'],
                'proposed_amount_fy2': amounts['plus_2'],
            })

        if not vals_list:
            raise UserError(_("No accounts found to populate Tier 2 lines."))

        self.env['budget.ceiling.tier2.line'].create(vals_list)

        return True
        

        
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
    
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
    
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue
    
            arch_str = view_meta.get('arch')
            if not arch_str:
                continue
    
            try:
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue
    
            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue
    
                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )
    
                if not plan or plan not in company_allowed_plans:
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue
    
                node.set("string", plan.name or field_name.capitalize())
    
                
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
                if field_name == 'segment1':
                    continue   # domain comes from segment1_domain in the arch
                else:
                    node.set(
                        "domain",
                        f"[('id','child_of',{allowed_ids}),"
                        f"('block_entries','=',False)]"
                    )
                    # else:
                    #     node.set(
                    #         "domain",
                    #         "[('block_entries','=',False)]"
                    #     )
    
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
    
        return res

        


class BudgetCeilingTier2Line(models.Model):
    _name = 'budget.ceiling.tier2.line'
    _description = 'Budget Ceiling Tier 2 Line'
    _rec_name = "segment1"

    tier2_id = fields.Many2one(
        'budget.ceiling.tier2',
        string="Tier 2",
        required=True,
        ondelete='cascade'
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Organization (Segment1)",
        required=True
    )

    

    account_id = fields.Many2one(
        'account.account',
        string="Account",
        required=True,
        context={'show_parent_account': True}
    )
    proposed_amount = fields.Monetary(
        string="Proposed Amount"
    )
    proposed_amount_fy1 = fields.Monetary(
        string="Proposed Amount FY1"
    )
    proposed_amount_fy2 = fields.Monetary(
        string="Proposed Amount FY2"
    )

    label_proposed_amount = fields.Char(
        string="Label Proposed Amount", compute="_compute_fy_labels"
    )
    label_proposed_amount_fy1 = fields.Char(
        string="Label Proposed Amount FY1", compute="_compute_fy_labels"
    )
    label_proposed_amount_fy2 = fields.Char(
        string="Label Proposed Amount FY2", compute="_compute_fy_labels"
    )

    company_id = fields.Many2one(
        related='tier2_id.company_id',
        store=True,
        readonly=True
    )
    currency_id = fields.Many2one(
        related='tier2_id.currency_id',
        readonly=True
    )


    active_year_type = fields.Selection(
        [
            ('current', 'Current FY'),
            ('plus_1', 'FY + 1'),
            ('plus_2', 'FY + 2'),
        ],
       
    )

    organization_detail_ids = fields.One2many(
        'budget.ceiling.tier2.organization',
        'tier2_line_id',
        string="Organization Details",
        domain=[('year_type', '=', 'current')]
    )

    organization_fy1_ids = fields.One2many(
        'budget.ceiling.tier2.organization',
        'tier2_line_id',
        string="FY1 Organizations",
        domain=[('year_type', '=', 'plus_1')]
    )

    organization_fy2_ids = fields.One2many(
        'budget.ceiling.tier2.organization',
        'tier2_line_id',
        string="FY2 Organizations",
        domain=[('year_type', '=', 'plus_2')]
    )
    
    balance = fields.Monetary(
        string="Variance",
        compute="_compute_balance",
        store=True
    )
    
    
    balance_fy1 = fields.Monetary(
        string="Variance FY+1",
        compute="_compute_balance",
        store=True
    )
    
    
    balance_fy2 = fields.Monetary(
        string="Variance FY+2",
        compute="_compute_balance",
        store=True
    )

    ceiling_type = fields.Selection([
        ('tax', 'Tax'),
        ('non_tax', 'Non-Tax'),
        ('centrally_managed', 'Centrally Managed Revenues'),
        ('recurrent_expenditure', 'Recurrent Expenditure'),
        ('capital_expenditure', 'Capital Expenditure'),
        ('centrally_managed_expenses', 'Centrally Managed Expenses'),
    ], string="Ceiling Type - Config")

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type',
        string="Ceiling Type",
        required=True
    )



    
    @api.constrains(
        'proposed_amount',
        'proposed_amount_fy1',
        'proposed_amount_fy2',
        'organization_detail_ids',
        'organization_detail_ids.proposed_amount',
        'organization_fy1_ids',
        'organization_fy1_ids.proposed_amount',
        'organization_fy2_ids',
        'organization_fy2_ids.proposed_amount',
    )
    def _check_proposed_amount_limits(self):
        for rec in self:

            total_current = sum(rec.organization_detail_ids.mapped('proposed_amount'))
            total_fy1 = sum(rec.organization_fy1_ids.mapped('proposed_amount'))
            total_fy2 = sum(rec.organization_fy2_ids.mapped('proposed_amount'))

            # Current FY
            if rec.proposed_amount is not False and total_current > rec.proposed_amount:
                raise ValidationError(_("Proposed Amount Exceeds"))

            # FY1
            if rec.proposed_amount_fy1 is not False and total_fy1 > rec.proposed_amount_fy1:
                raise ValidationError(_("Proposed Amount Exceeds"))

            # FY2
            if rec.proposed_amount_fy2 is not False and total_fy2 > rec.proposed_amount_fy2:
                raise ValidationError(_("Proposed Amount Exceeds"))
    @api.depends(
    'proposed_amount',
    'proposed_amount_fy1',
    'proposed_amount_fy2',

    'organization_detail_ids.proposed_amount',
    'organization_fy1_ids.proposed_amount',
    'organization_fy2_ids.proposed_amount',
    )
    def _compute_balance(self):
        for rec in self:
    
            
            total_current = sum(rec.organization_detail_ids.mapped('proposed_amount'))
            rec.balance = rec.proposed_amount - total_current
    
           
            total_fy1 = sum(rec.organization_fy1_ids.mapped('proposed_amount'))
            rec.balance_fy1 = rec.proposed_amount_fy1 - total_fy1
    
           
            total_fy2 = sum(rec.organization_fy2_ids.mapped('proposed_amount'))
            rec.balance_fy2 = rec.proposed_amount_fy2 - total_fy2

    # def _open_year_detail(self, year_type):
    #     self.ensure_one()
    #
    #     self.write({
    #         'active_year_type': year_type,
    #         'budget_ceiling_type_id': self.budget_ceiling_type_id.id,
    #     })
    #
    #     return {
    #         'type': 'ir.actions.act_window',
    #         'name': _('Organization Details'),
    #         'res_model': 'budget.ceiling.tier2.line',
    #         'view_mode': 'form',
    #         'res_id': self.id,
    #         'target': 'current',
    #         'context': {
    #             'active_year_type': year_type,
    #         },
    #     }
    
    def _open_detail_view(self, year_type):
        self.ensure_one()
    
        action_map = {
            'current': 'tbip_budget_control.action_tier2_line_current',
            'plus_1': 'tbip_budget_control.action_tier2_line_fy1',
            'plus_2': 'tbip_budget_control.action_tier2_line_fy2',
        }
    
        # action = self.env.ref(action_map[year_type]).read()[0]
        action = self.env['ir.actions.act_window']._for_xml_id(action_map[year_type])

        action['res_id'] = self.id
        return action

    def action_open_current_details(self):
        return self._open_detail_view('current')

    def action_open_fy1_details(self):
        return self._open_detail_view('plus_1')

    def action_open_fy2_details(self):
        return self._open_detail_view('plus_2')


    @api.depends('tier2_id.fiscal_year_id')
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.tier2_id.fiscal_year_id

            year = None
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year


            rec.label_proposed_amount     = _("%s Proposed Amount", year)     if year else _("Proposed Amount")
            rec.label_proposed_amount_fy1 = _("%s Proposed Amount", year + 1) if year else _("Proposed Amount")
            rec.label_proposed_amount_fy2 = _("%s Proposed Amount", year + 2) if year else _("Proposed Amount")


    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
    
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        user = self.env.user
    
        for view_type in ['form', 'list']:
            view_meta = res['views'].get(view_type)
            if not view_meta:
                continue
    
            arch_str = view_meta.get('arch')
            if not arch_str:
                continue
    
            try:
                if isinstance(arch_str, bytes):
                    arch = etree.fromstring(arch_str)
                else:
                    arch = etree.fromstring(arch_str.encode('utf-8'))
            except Exception:
                continue
    
            for node in arch.xpath("//field"):
                field_name = node.get("name")
                if not field_name or not field_name.startswith("segment"):
                    continue
    
                plan = self.env['account.analytic.plan'].search(
                    [('segments', '=', field_name)], limit=1
                )
    
                if not plan or plan not in company_allowed_plans:
                    node.set("column_invisible", "1")
                    try:
                        modifiers = json.loads(node.get('modifiers') or '{}')
                    except Exception:
                        modifiers = {}
                    modifiers['column_invisible'] = True
                    node.set('modifiers', json.dumps(modifiers))
                    continue
    
                node.set("string", plan.name or field_name.capitalize())
    
                
                allowed_field = f'allowed_{field_name}_ids'
                allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
                allowed_ids = allowed_values.ids
                # if field_name == 'segment1':
                #     node.set(
                #         "domain",
                #         f"[('id','child_of',{allowed_ids}),"
                #         f"('tier_type_id.tier','=',2),"
                #         f"('block_entries','=',False)]"
                #         )
                # else:
                #     # if allowed_ids:
                #     node.set(
                #         "domain",
                #         f"[('id','child_of',{allowed_ids}),"
                #
                #         f"('block_entries','=',False)]"
                #     )
                #     # else:
                #     #     node.set(
                #     #         "domain",
                #     #         "[('block_entries','=',False)]"
                #     #     )
                if field_name == 'segment1':
                    if allowed_ids:
                        node.set(
                            "domain",
                            f"[('id','child_of',{allowed_ids}),"
                            f"('tier_type_id.tier','=',2),"
                            f"('block_entries','=',False)]"
                        )
                    else:
                        node.set(
                            "domain",
                            f"[('plan_id','=',{plan.id}),"
                            f"('tier_type_id.tier','=',2),"
                            f"('block_entries','=',False)]"
                        )
                else:
                    if allowed_ids:
                        node.set(
                            "domain",
                            f"[('id','child_of',{allowed_ids}),"
                            f"('block_entries','=',False)]"
                        )
                    else:
                        node.set(
                            "domain",
                            f"[('plan_id','=',{plan.id}),"
                            f"('block_entries','=',False)]"
                        )
    
            view_meta['arch'] = etree.tostring(arch, encoding='unicode')
    
        return res
    
    def _load_organizations(self, year_type):
        self.ensure_one()

        tier2_types = self.env['tier.type'].search([('tier', '=', 2)])
        if not tier2_types:
            raise UserError(_("Tier Type with Tier = 2 is not defined."))

        existing = self.env['budget.ceiling.tier2.organization'].search([
            ('tier2_line_id', '=', self.id),
            ('year_type', '=', year_type),
        ])
        existing.unlink()

        expenditure_types = (
            'recurrent_expenditure', 'capital_expenditure',
            'centrally_managed_expenses', 'technical_expenditure',
        )
        ctype = self.tier2_id.budget_ceiling_type_id.type
        tier_field = 'tier_type_id' if ctype in expenditure_types else 'revenue_tier_type_id'

        organizations = self.env['account.analytic.account'].search([
            ('id', 'child_of', self.segment1.id),
            ('id', '!=', self.segment1.id),
            (tier_field, 'in', tier2_types.ids),
            ('block_entries', '=', False),
        ])

        if not organizations:
            raise UserError(_("No child organizations found for the selected Segment1."))
        
        default_segment2_id = self.env['ir.config_parameter'].sudo().get_param(
        'tbip_budget_control.segment2'
        )
        default_segment2_id = int(default_segment2_id) if default_segment2_id and default_segment2_id.isdigit() else False

        vals_list = [{
            'tier2_line_id': self.id,
            'year_type': year_type,
            'segment1': org.id,
            'segment2': default_segment2_id,
            'proposed_amount': 0.0,
        } for org in organizations]

        self.env['budget.ceiling.tier2.organization'].create(vals_list)
    

    def action_load_current_organizations(self):
        self.write({'active_year_type': 'current'})
        return self._load_organizations('current')


    def action_load_fy1_organizations(self):
        self.write({'active_year_type': 'plus_1'})
        return self._load_organizations('plus_1')


    def action_load_fy2_organizations(self):
        self.write({'active_year_type': 'plus_2'})
        return self._load_organizations('plus_2')

    def _get_year_from_type(self, base_year, year_type):
        if year_type == 'current':
            return base_year
        elif year_type == 'plus_1':
            return base_year + 1
        elif year_type == 'plus_2':
            return base_year + 2
        return base_year  

    def action_export_template(self):
        self.ensure_one()

        import io
        import base64
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, Protection
        from openpyxl.utils import get_column_letter

        year_type = self.env.context.get('active_year_type') or self.active_year_type or 'current'

        details = self.env['budget.ceiling.tier2.organization'].search([
            ('tier2_line_id', '=', self.id),
            ('year_type', '=', year_type),

        ])

        if not details:
            raise UserError(_('No detail records found for the active view. Load organizations first.'))

        fy = self.tier2_id.fiscal_year_id
        base_year = None

        if fy:
            base_year = fy.date_from.year if fy.date_from else (
                fy.date_to.year if fy.date_to else None
            )

        computed_year = self._get_year_from_type(base_year, year_type) if base_year else None
        year_label = str(computed_year) if computed_year else 'FY'


        wb = Workbook()
        ws = wb.active
        ws.title = 'Ceiling Tier2 Details'

        header_font = Font(bold=True, color='FFFFFF', size=11)
        header_fill = PatternFill(start_color='4472C4', fill_type='solid')

        locked_font = Font(color='1F3864')
        locked_fill = PatternFill(start_color='E2EFDA', fill_type='solid')

        edit_fill = PatternFill(start_color='FFFDE7', fill_type='solid')

        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin'),
        )

        center = Alignment(horizontal='center')
        left = Alignment(horizontal='left')
        right = Alignment(horizontal='right')


        headers = [
            'Org Code', 'Organization',
            'Program', 'Geo-Location', 'Source of Fund',
            'project',
            f'{year_label} Proposed Amount',
        ]

        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center
            cell.border = thin_border

        ws.row_dimensions[1].height = 22

        for row_idx, det in enumerate(details, 2):
            s1 = det.segment1  # Organization
            s2 = det.segment3  # Program
            s4 = det.segment4  # Geo Location
            s5 = det.segment5  # Source of Fund
            project = det.segment6  # Project

            row_data = [
                s1.code if s1 else '',
                s1.name if s1 else '',
                s2.code if s2 else '',
                s4.code if s4 else '',
                s5.code if s5 else '',
                project.code if project else '',
                det.proposed_amount or 0.0,
            ]

            ws.row_dimensions[row_idx].height = 22

            for col, val in enumerate(row_data, 1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                cell.border = thin_border

                if col in [1, 2]:
                    cell.font = locked_font
                    cell.fill = locked_fill
                    cell.alignment = left
                    cell.protection = Protection(locked=True)
                else:
                    cell.fill = edit_fill
                    cell.alignment = right
                    cell.number_format = '#,##0.00'
                    cell.protection = Protection(locked=False)

        for col in ws.columns:
            col_letter = get_column_letter(col[0].column)

            # Start with header length
            max_length = len(str(col[0].value)) if col[0].value else 0

            for cell in col[1:]:
                try:
                    if cell.value:
                        max_length = max(max_length, len(str(cell.value)))
                except:
                    pass

            adjusted_width = max(max_length + 4, 22)

            if adjusted_width > 50:
                adjusted_width = 50

            ws.column_dimensions[col_letter].width = adjusted_width

        ws.auto_filter.ref = f"A1:G{len(details) + 1}"
        ws.freeze_panes = 'A2'

        note_row = len(details) + 3

        ws.cell(note_row, 1, 'INSTRUCTIONS:').font = Font(bold=True, color='4472C4')

        instructions = [
            'Enter numeric values only in the highlighted (yellow) cells.',
            'Green cells are reference data — do not modify them.',
            'Org Code in column A must not be changed (used for import matching).',
            'Only numeric values accepted. Text or special characters will cause import errors.',
            f'Data: {self.ceiling_type} | {year_type} | FY: {computed_year}',
        ]

        for i, text in enumerate(instructions):
            ws.cell(note_row + 1 + i, 1, f'• {text}')

        ws.protection.sheet = True


        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        file_data = base64.b64encode(buf.read())

        safe_name = (self.tier2_id.display_name or 'Tier1').replace('/', '_')
        fname = f'Tier2_Ceilings_{safe_name}.xlsx'

        attachment = self.env['ir.attachment'].create({
            'name': fname,
            'type': 'binary',
            'datas': file_data,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }     

    def action_open_import_tier2_wizard(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Ceiling Tier2 Details'),
            'res_model': 'budget.ceiling.tier2.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_tier2_line_id': self.id,
                'default_year_type': self.env.context.get('active_year_type') or self.active_year_type or 'current',
            }
        }   


class BudgetCeilingTier2Detail(models.Model):
    _name = 'budget.ceiling.tier2.detail'
    _description = 'Budget Ceiling Tier 2 Detail'
    _rec_name = 'segment1'

    tier2_line_id = fields.Many2one(
        'budget.ceiling.tier2.line',
        string="Tier 2 Line",
        required=True,
        ondelete='cascade'
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Organization (Segment1)",
        required=True
    )
    segment2 = fields.Many2one('account.analytic.account', string="Segment2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment10")

    year_type = fields.Selection(
        [
            ('current', 'Current FY'),
            ('plus_1', 'FY + 1'),
            ('plus_2', 'FY + 2'),
        ],
        string="Year Type",
        required=True
    )

    planned_amount = fields.Monetary(string="Proposed Amt")
    variance = fields.Monetary(
        string="Variance",
        compute="_compute_variance",
        store=True,
    )

    company_id = fields.Many2one(
        related='tier2_line_id.company_id',
        store=True,
        readonly=True
    )
    currency_id = fields.Many2one(
        related='company_id.currency_id',
        readonly=True
    )
   
    ceiling_type = fields.Selection(
        selection=[
            ('tax', 'Tax'),
            ('non_tax', 'Non-Tax'),
            ('centrally_managed', 'Centrally Managed Revenues'),
            ('recurrent_expenditure', 'Recurrent Expenditure'),
            ('capital_expenditure', 'Capital Expenditure'),
            ('centrally_managed_expenses', 'Centrally Managed Expenses'),
        ],
        string="Ceiling Type - Config",
        store=True
    )

    budget_ceiling_type_id = fields.Many2one(
        'budget.ceiling.type', related="tier2_line_id.budget_ceiling_type_id",
        string="Ceiling Type", store=True)

    fiscal_year_id = fields.Many2one(
        related='tier2_line_id.tier2_id.fiscal_year_id',
        store=True, readonly=True, string="Fiscal Year"
    )

    proposed_amount = fields.Monetary(related="tier2_line_id.proposed_amount", store=True)
    proposed_amount_fy1 = fields.Monetary(related="tier2_line_id.proposed_amount_fy1", store=True)
    proposed_amount_fy2 = fields.Monetary(related="tier2_line_id.proposed_amount_fy2", store=True)
    label_proposed_amount = fields.Char(compute="_compute_fy_labels")
    label_proposed_amount_fy1 = fields.Char(compute="_compute_fy_labels")
    label_proposed_amount_fy2 = fields.Char(compute="_compute_fy_labels")

    budget_circular_id = fields.Many2one(
        'budget.circular',
        string='Budget Circular'
    )

    ceiling_type_code = fields.Selection(
        related='budget_ceiling_type_id.type',
        store=True,
        string='Ceiling Type Code'
    )        


      

class BudgetCeilingTier2Organization(models.Model):
    _name = 'budget.ceiling.tier2.organization'
    _description = 'Tier 2 Organization Details'

    tier2_line_id = fields.Many2one(
        'budget.ceiling.tier2.line',
        string="Tier 2 Line",
        required=True,
        ondelete='cascade'
    )

    year_type = fields.Selection(
        [
            ('current', 'Current FY'),
            ('plus_1', 'FY + 1'),
            ('plus_2', 'FY + 2'),
        ],
        required=True
    )

    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Parent Organization",
        required=True,
        readonly=True
    )
    segment2 = fields.Many2one('account.analytic.account',string="Segment2")
    segment3 = fields.Many2one('account.analytic.account',string="Segment3")
    segment4 = fields.Many2one('account.analytic.account',string="Segment4")
    segment5 = fields.Many2one('account.analytic.account',string="Segment5")
    segment6 = fields.Many2one('account.analytic.account',string="Segment6")
    segment7 = fields.Many2one('account.analytic.account',string="Segment7")
    segment8 = fields.Many2one('account.analytic.account',string="Segment8")
    segment9 = fields.Many2one('account.analytic.account',string="Segment9")
    segment10 = fields.Many2one('account.analytic.account',string="Segment10")

    organization_id = fields.Many2one(
        'account.analytic.account',
        string="Organization",
       
    )

    proposed_amount = fields.Monetary(string="Proposed Amount")

    currency_id = fields.Many2one(
        related='tier2_line_id.currency_id',
        readonly=True
    )