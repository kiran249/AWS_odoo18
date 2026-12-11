from odoo import models, fields,api,_
import json
from lxml import etree
import json
import io
import base64
import pandas as pd
import re
from odoo.exceptions import ValidationError, UserError
import logging
_logger = logging.getLogger(__name__)

class BudgetCeiling(models.Model):
    _name = 'budget.ceiling'
    _description = 'Budget Ceiling'
    _inherit = ['mail.thread']
    

    seq = fields.Integer(string="Sequence")
    name = fields.Char(string="Name")
    fiscal_year_id=fields.Many2one('account.fiscal.year',string="Budget Year",required=True)
    tier_type_id=fields.Many2one('tier.type',string="Tier Type", required=True)
    company_id = fields.Many2one(
    'res.company',
    string="Company",
    default=lambda self: self.env.company
)
    ceiling_line_ids = fields.One2many(
        'budget.ceiling.line',
        'ceiling_id',
        string="Ceiling Lines"
    )
    model_name = fields.Char(string='Model Name', compute='_compute_model_name')
    budget_content = fields.Html(string='Budget Ceiling Content', sanitize=False, translate=True)
    account_chapter_id=fields.Many2one('account.chapter',string="Group",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)
    tier_layer = fields.Selection(
        related='tier_type_id.layer',
        string='Tier Layer',
        store=True,
        readonly=True
    )
    
    
    @api.depends('account_chapter_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.account_chapter_id:
                domain = [('parent_id', '=', rec.account_chapter_id.id)]
            else:
                domain = [('id', '=', False)] 
            rec.account_chapter_domain = json.dumps(domain)
    
   
   
    
    ceiling_content = fields.Char(string="Ceiling Content")
    # def _get_next_seq(self):
    #     last_record = self.search([('seq', '>', 0)], order="seq desc", limit=1)
    #     return (last_record.seq or 0) + 1 if last_record else 1
    def _compute_model_name(self):
        for rec in self:
            rec.model_name = 'budget.ceiling'
            
            
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '') == '':
                vals['name'] = self.env['ir.sequence'].next_by_code('tbip.budget.ceiling') or 'New'
        return super().create(vals_list)
    
    
    def action_fetch_from_strategic_ceiling(self):
        for rec in self:
            rec.ceiling_line_ids.unlink()

            if not rec.tier_type_id:
                raise ValidationError("Please select a Tier Type before fetching data.")

            layer = rec.tier_type_id.layer
            if not layer:
                raise ValidationError(
                    f"Tier Type '{rec.tier_type_id.name}' has no Layer configured (Central/Local)."
                )

            if not rec.account_chapter_id and not rec.account_sub_chapter_id:
                raise ValidationError("Please select at least Group or Sub Group.")

            strategic_ceiling = self.env['budget.strategic.ceiling'].search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
            ], limit=1)

            if not strategic_ceiling:
                raise ValidationError("No Budget Strategic Ceiling found for the selected Fiscal Year.")

            lines = strategic_ceiling.strategic_ceiling_line_ids

            if not lines:
                raise ValidationError("No lines found in Budget Strategic Ceiling.")

            # Filter by chapter/sub-chapter
            if rec.account_chapter_id and rec.account_sub_chapter_id:
                lines = lines.filtered(lambda l:
                    l.account_chapter_id.id == rec.account_chapter_id.id and
                    l.account_sub_chapter_id.id == rec.account_sub_chapter_id.id
                )
            elif rec.account_chapter_id:
                lines = lines.filtered(lambda l:
                    l.account_chapter_id.id == rec.account_chapter_id.id
                )
            elif rec.account_sub_chapter_id:
                lines = lines.filtered(lambda l:
                    l.account_sub_chapter_id.id == rec.account_sub_chapter_id.id
                )

            if not lines:
                raise ValidationError("No matching lines found in Budget Strategic Ceiling for the selected Group/Sub Group.")

            for line in lines:
                vals = {
                    'ceiling_id':              rec.id,
                    'account_chapter_id':      line.account_chapter_id.id,
                    'account_sub_chapter_id':  line.account_sub_chapter_id.id,
                    'account_id':              line.account_id.id,
                    # These always come from strategic ceiling planned/projected amounts
                    'planned_amount':          line.planned_amount,
                    'plus_1_projected_amount': line.plus_1_projected_amount,
                    'plus_2_projected_amount': line.plus_2_projected_amount,
                    'seq':                     line.seq,
                    'sequence':                line.sequence,
                }

                # Based on layer, populate the corresponding tier fields
                if layer == 'central':
                    vals.update({
                        'fy_tier1_central':   line.fy_tier1_central,
                        'fy_1_tier1_central': line.fy_1_tier1_central,
                        'fy_2_tier1_central': line.fy_2_tier1_central,
                    })
                elif layer == 'local':
                    vals.update({
                        'fy_tier1_local':   line.fy_tier1_local,
                        'fy_1_tier1_local': line.fy_1_tier1_local,
                        'fy_2_tier1_local': line.fy_2_tier1_local,
                    })

                self.env['budget.ceiling.line'].create(vals)
            
            
    
    def action_fetch_from_resource_envelope(self):
        for rec in self: 
            rec.ceiling_line_ids.unlink()
    
            planning = self.env['budget.planning'].search([
                ('fiscal_year_id', '=', rec.fiscal_year_id.id),
            ], limit=1)
    
            if not planning:
                raise ValidationError("No Budget Planning found for selected Fiscal Year.")
    
            
            if not rec.account_chapter_id and not rec.account_sub_chapter_id:
                raise ValidationError("Please select atleast Group or Sub Group.")
    
            
            lines = planning.planning_line_ids

           
            if rec.account_chapter_id and rec.account_sub_chapter_id:
                #Exact match
                lines = lines.filtered(lambda l:
                    l.account_chapter_id.id == rec.account_chapter_id.id and
                    l.account_sub_chapter_id.id == rec.account_sub_chapter_id.id
                )
            
            elif rec.account_chapter_id:
                lines = lines.filtered(lambda l:
                    l.account_chapter_id.id == rec.account_chapter_id.id
                )
            
            elif rec.account_sub_chapter_id:
                lines = lines.filtered(lambda l:
                    l.account_sub_chapter_id.id == rec.account_sub_chapter_id.id
                )
    
            
            if not lines:
                raise ValidationError("No matching records found in Budget Planning.")
    
            
           
            selected_lines = lines.filtered(
                lambda l: not lines.filtered(lambda x: x.parent_line_id == l)
            )
    
            
            for line in selected_lines:
                self.env['budget.ceiling.line'].create({
                    'ceiling_id': rec.id,
                    'account_chapter_id': line.account_chapter_id.id,
                    'account_sub_chapter_id': line.account_sub_chapter_id.id,
                    'account_id': line.account_id.id,
                    'planned_amount': line.amt_current,
                    'level': line.level,
                    'plus_1_projected_amount':line.amt_plus_1,
                    'plus_2_projected_amount':line.amt_plus_2,
                    'accounts_control': line.accounts_control,
                    'seq': line.seq,
                    'sequence': line.sequence
                })
    
    
    
    def action_export_xlsx_report(self):
        records = self
        if not records:
            raise UserError(_("No records selected to export."))

        output = io.BytesIO()

        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            wb = writer.book
            ws = wb.add_worksheet('Budget Ceiling')
            writer.sheets['Budget Ceiling'] = ws

            # ================= FORMATS =================
            # locked=True is default in xlsxwriter; protection only kicks in when ws.protect() is called
            fmt_title = wb.add_format({
                'bold': True, 'font_size': 14,
                'font_color': '#FFFFFF', 'bg_color': '#2E4057',
                'align': 'center', 'valign': 'vcenter',
                'locked': True,
            })
            fmt_header = wb.add_format({
                'bold': True, 'font_size': 10,
                'font_color': '#FFFFFF', 'bg_color': '#048A81',
                'align': 'center', 'valign': 'vcenter',
                'border': 1, 'locked': True,
            })
            fmt_cell = wb.add_format({
                'border': 1, 'locked': True,
            })
            fmt_alt = wb.add_format({
                'border': 1, 'bg_color': '#F0F4F8', 'locked': True,
            })
            fmt_amount = wb.add_format({
                'border': 1, 'num_format': '#,##0.00',
                'align': 'right', 'locked': True,
            })
            fmt_alt_amount = wb.add_format({
                'border': 1, 'num_format': '#,##0.00',
                'align': 'right', 'bg_color': '#F0F4F8', 'locked': True,
            })
            label_fmt = wb.add_format({
                'bold': True, 'border': 1, 'locked': True,
            })
            value_fmt = wb.add_format({
                'border': 1, 'locked': True,
            })

            # ================= TITLE =================
            ws.merge_range(0, 0, 0, 11, 'Budget Ceiling Report', fmt_title)
            ws.set_row(0, 28)

            # ================= MAIN FORM =================
            row = 1
            ws.set_column(0, 0, 18)
            ws.set_column(1, 1, 30)
            ws.set_column(2, 2, 18)
            ws.set_column(3, 3, 30)

            for rec in records:
                ws.write(row, 0, "Name", label_fmt)
                ws.write(row, 1, rec.name or '', value_fmt)
                ws.write(row, 3, "Budget Year", label_fmt)
                ws.write(row, 4, rec.fiscal_year_id.name or '', value_fmt)
                row += 1

                ws.write(row, 0, "Tier Type", label_fmt)
                ws.write(row, 1, rec.tier_type_id.name or '', value_fmt)
                ws.write(row, 3, "Company", label_fmt)
                ws.write(row, 4, rec.company_id.name or '', value_fmt)
                row += 1

                ws.write(row, 0, "Group", label_fmt)
                ws.write(row, 1, rec.account_chapter_id.name if rec.account_chapter_id else '', value_fmt)
                ws.write(row, 3, "Sub Group", label_fmt)
                ws.write(row, 4, rec.account_sub_chapter_id.name if rec.account_sub_chapter_id else '', value_fmt)
                row += 2

            # ================= DISAGGREGATED MAPS =================
            # Key: (fiscal_year_id, account_chapter_id, account_sub_chapter_id, tier, account_id)
            # account_id isolates each line so other lines of the same ceiling don't bleed in.
            # Ceilings with the same fiscal_year + group + sub_group + tier BUT different tier_type
            # records (e.g. T1 LOCAL vs T1 CENTRAL both tier=1) are still summed — that's the
            # cross-ceiling aggregation requirement.

            all_ceilings = self.env['budget.ceiling'].search([
                ('fiscal_year_id', 'in', records.mapped('fiscal_year_id').ids),
                ('tier_type_id.tier', 'in', records.mapped('tier_type_id.tier')),
            ])

            disagg_map_current = {}
            disagg_map_plus1   = {}
            disagg_map_plus2   = {}

            for ceiling in all_ceilings:
                for line in ceiling.ceiling_line_ids:
                    key = (
                        ceiling.fiscal_year_id.id,
                        line.account_chapter_id.id,
                        line.account_sub_chapter_id.id,
                        ceiling.tier_type_id.tier,
                        line.account_id.id,          # ← per-line isolation
                    )

                    total_current = sum(
                        d.planned_amount for d in line.details_ids
                        if d.year_type == 'current'
                    )
                    total_plus1 = sum(
                        d.planned_amount for d in line.details_plus_1_ids
                        if d.year_type == 'plus_1'
                    )
                    total_plus2 = sum(
                        d.planned_amount for d in line.details_plus_2_ids
                        if d.year_type == 'plus_2'
                    )

                    disagg_map_current[key] = disagg_map_current.get(key, 0) + total_current
                    disagg_map_plus1[key]   = disagg_map_plus1.get(key, 0)   + total_plus1
                    disagg_map_plus2[key]   = disagg_map_plus2.get(key, 0)   + total_plus2

            # ================= DYNAMIC HEADERS =================
            all_lines = records.mapped('ceiling_line_ids')
            first_line = all_lines[:1]

            label_planned = first_line.label_planned_amount if first_line else "Planned Amount"
            label_plus1   = first_line.label_plus_1_projected_amount if first_line else "FY+1 Projected Amount"
            label_plus2   = first_line.label_plus_2_projected_amount if first_line else "FY+2 Projected Amount"

            year = label_planned.split()[0] if label_planned else "FY"
            try:
                year_int   = int(year)
                year_plus1 = str(year_int + 1)
                year_plus2 = str(year_int + 2)
            except ValueError:
                year_plus1 = "FY+1"
                year_plus2 = "FY+2"

            headers = [
                'Group',
                'Sub Group',
                'Account',
                label_planned,
                f'{year} Disaggregated Amount',
                f'{year} Balance',
                label_plus1,
                f'{year_plus1} Disaggregated Amount',
                f'{year_plus1} Balance',
                label_plus2,
                f'{year_plus2} Disaggregated Amount',
                f'{year_plus2} Balance',
            ]

            num_cols = len(headers)  # 12

            ws.merge_range(row, 0, row, num_cols - 1, 'Ceiling Lines', fmt_title)
            row += 1

            col_widths = [25, 25, 50, 20, 28, 20, 25, 28, 20, 25, 28, 20]

            for col_idx, (header, width) in enumerate(zip(headers, col_widths)):
                ws.set_column(col_idx, col_idx, width)
                ws.write(row, col_idx, header, fmt_header)

            row += 1

            # ================= DATA ROWS =================
            line_index = 0

            for rec in records:
                lines = rec.ceiling_line_ids.sorted(key=lambda l: (l.seq, l.id))

                for line in lines:
                    key = (
                        rec.fiscal_year_id.id,
                        line.account_chapter_id.id,
                        line.account_sub_chapter_id.id,
                        rec.tier_type_id.tier,
                        line.account_id.id,          # ← must match map key
                    )

                    disagg_current = disagg_map_current.get(key, 0)
                    disagg_plus1   = disagg_map_plus1.get(key, 0)
                    disagg_plus2   = disagg_map_plus2.get(key, 0)

                    balance_current = line.planned_amount          - disagg_current
                    balance_plus1   = line.plus_1_projected_amount - disagg_plus1
                    balance_plus2   = line.plus_2_projected_amount - disagg_plus2

                    # sudo + context bypasses view-type account access restriction
                    account     = line.account_id.with_context(show_parent_account=True).sudo()
                    indent      = ' ' * (line.level or 0)
                    account_str = f"{indent}{account.code or ''} {account.name or ''}".strip()

                    values = [
                        line.account_chapter_id.name if line.account_chapter_id else '',
                        line.account_sub_chapter_id.name if line.account_sub_chapter_id else '',
                        account_str,
                        line.planned_amount,
                        disagg_current,
                        balance_current,
                        line.plus_1_projected_amount,
                        disagg_plus1,
                        balance_plus1,
                        line.plus_2_projected_amount,
                        disagg_plus2,
                        balance_plus2,
                    ]

                    is_alt = line_index % 2

                    for col_idx, val in enumerate(values):
                        if col_idx >= 3:
                            fmt = fmt_alt_amount if is_alt else fmt_amount
                        else:
                            fmt = fmt_alt if is_alt else fmt_cell
                        ws.write(row, col_idx, val, fmt)

                    row += 1
                    line_index += 1

            ws.freeze_panes(row - line_index, 0)

            # ================= SHEET PROTECTION =================
            # Locks all cells so no one can edit values.
            # All formats already have locked=True (xlsxwriter default).
            # No password — remove the argument to add one if needed.
            ws.protect()

        # ================= SAVE =================
        file_data = base64.b64encode(output.getvalue())

        filename = 'budget_ceiling_report.xlsx'
        if len(records) == 1:
            filename = f'Budget Ceiling - {records.name or records.id}.xlsx'

        attachment = self.env['ir.attachment'].create({
            'name':      filename,
            'type':      'binary',
            'datas':     file_data,
            'res_model': self._name,
            'res_id':    records[0].id if len(records) == 1 else False,
        })

        return {
            'type': 'ir.actions.act_url',
            'url':  f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
 
    
                        
    
  
    
    
    
    
    def _process_dynamic_placeholders(self, record_object,  content=None):
        """Process dynamic placeholders in the content and replace with actual values""" 
        if not self.budget_content:
            return ''
        content = content or self.budget_content
        def get_field_value(obj, field_path):
            try:
                current = obj.sudo()
                field = None
                last_record = None 

                parts = field_path.split('.')

                for i, part in enumerate(parts):
                    if not hasattr(current, part):
                        return ''

                    if hasattr(current, '_fields') and part in current._fields:
                        field = current._fields[part]

                        if i == len(parts) - 1:
                            last_record = current
                            value = getattr(current, part)
                            break

                    current = getattr(current, part)

                    if hasattr(current, 'sudo') and hasattr(current, '_name'):
                        current = current.sudo()

                if not field:
                    return ''


                if field.type == 'binary' and last_record:
                    return f'''
                        <img src="/web/image/{last_record._name}/{last_record.id}/{field.name}"
                            style="max-height:80px;"/>
                    '''


                if hasattr(value, 'display_name'):
                    return value.display_name or ''

                if isinstance(value, (list, tuple)):
                    return ', '.join([
                        getattr(x, 'display_name', getattr(x, 'name', ''))
                        for x in value
                    ])

                return str(value or '')

            except Exception as e:
                _logger.error(f"Error getting field value for {field_path}: {e}")
                return ''
        # Use regex substitution instead of string replacement for better accuracy
        import re
        def replace_t_out(match):
            """Replace <t t-out="object.field"></t> tags"""
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            _logger.info(f"Replacing t-out {match.group(0)} with: {value}")
            return str(value)
        def replace_t_field(match):
            """Replace <t t-field="object.field"/> tags"""
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            _logger.info(f"Replacing t-field {match.group(0)} with: {value}")
            return str(value)
        def replace_mustache(match):
            """Replace {{object.field}} tags"""
            field_path = match.group(1).strip()
            value = get_field_value(record_object, field_path)
            _logger.info(f"Replacing mustache {match.group(0)} with: {value}")
            return str(value)
        # Apply replacements using regex substitution
        # Pattern 1: <t t-out="object.field_name"></t> (handles any content between tags)
        content = re.sub(r'<t\s+t-out="object\.([^"]+)"\s*>.*?</t>', replace_t_out, content, flags=re.DOTALL)
        # Pattern 2: <t t-field="object.field_name"/> (self-closing)
        content = re.sub(r'<t\s+t-field="object\.([^"]+)"\s*/>', replace_t_field, content)
        # Pattern 3: {{object.field_name}}
        content = re.sub(r'\{\{\s*object\.([^}]+)\s*\}\}', replace_mustache, content)
        
        # print("---------------", content)

        return content                        
    def _get_ceiling_lines_html(self):
        self.ensure_one()
    
        records = self.ceiling_line_ids.sorted(key=lambda r: (r.seq, r.id))
    
        if not records:
            return "<p>No Ceiling Lines</p>"
    
        def fmt(val):
            try:
                return f"{val:,.2f}" if val else "0.00"
            except Exception:
                return "0.00"
    
        def get_account_display(account):
            if not account:
                return ''
            acc = account.sudo().with_context(show_parent_account=True)
            code = acc.code or ''
            name = acc.name or ''
            
            return f"{name} - [{code}]" if code else name
    
        html = """
        <div style="margin-top:10px; margin-bottom:10px; font-size:11px;">
            <table style="width:100%; border-collapse:collapse; table-layout:fixed;" border="1">
    
                <thead style="background:#f0f0f0;">
                    <tr>
                        <th style="padding:6px; width:25%; text-align:left;">Group</th>
                        <th style="padding:6px; width:25%; text-align:left;">Sub Group</th>
                        <th style="padding:6px; width:30%; text-align:left;">Indent Name</th>
                        <th style="padding:6px; width:20%; text-align:right;">Planned Amount</th>
                    </tr>
                </thead>
    
                <tbody>
        """
    
        for rec in records:
            indent = (rec.level or 0) * 15
            is_parent = rec.accounts_control or rec.has_children
            font_weight = "font-weight:bold;" if is_parent else ""
    
            html += "<tr>"
    
            html += f"""
                <td style="padding:5px; text-align:left; {font_weight}; white-space:nowrap;">
                    {get_account_display(rec.account_chapter_id)}
                </td>
            """
    
            html += f"""
                <td style="padding:5px; {font_weight}">
                    {get_account_display(rec.account_sub_chapter_id)}
                </td>
            """
    
            html += f"""
                <td style="padding:5px; padding-left:{indent}px; {font_weight}">
                    {get_account_display(rec.account_id)}
                </td>
            """
    
            html += f'<td style="text-align:right; padding:5px; {font_weight}">{fmt(rec.planned_amount)}</td>'
            
    
            html += "</tr>"
    
        html += """
                </tbody>
            </table>
        </div>
        """
    
        return html
        
    def _process_budget_content(self):
        self.ensure_one()
    
        content = self.budget_content or ""
    
        # ✅ generate ceiling table
        ceiling_html = self._get_ceiling_lines_html()
    
        # ✅ EXACT SAME STYLE AS PLANNING
        content = re.sub(
            r'\{\{\s*object\.ceiling_content\s*\}\}',
            ceiling_html,
            content
        )
    
        content = re.sub(
            r'<t[^>]*t-out="object\.ceiling_content"[^>]*>.*?</t>',
            ceiling_html,
            content,
            flags=re.DOTALL
        )
    
        content = re.sub(
            r'<t[^>]*t-out="object\.ceiling_content"[^>]*/>',
            ceiling_html,
            content
        )
    
        # ✅ dynamic placeholders
        content = self._process_dynamic_placeholders(self, content=content)
    
        return content
class BudgetCeilingLine(models.Model):
    _name = 'budget.ceiling.line'
    _description = 'Budget Ceiling Line'
    _rec_name = 'indent_name'
    ceiling_id = fields.Many2one(
        'budget.ceiling',
        string="Budget Ceiling",
        ondelete='cascade'
    )
    company_id = fields.Many2one(
    'res.company',
    string="Company",
    related='ceiling_id.company_id',
    store=True,
    readonly=True
)

    account_chapter_id=fields.Many2one('account.chapter',string="Group",domain=lambda self: [('id', 'in', self.env['account.chapter'].search([]).mapped('parent_id.id'))])
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    account_id = fields.Many2one(
        "account.account", 
        string="Account",domain="[('company_ids', 'in', [company_id])]",
    context={'show_parent_account': True}

    )
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)
    
    details_ids = fields.One2many(
    'budget.ceiling.details',
    'ceiling_line_id',
    domain=[('year_type', '=', 'current')],
    string="Ceiling Details"
    )
    details_plus_1_ids = fields.One2many(
    'budget.ceiling.details',
    'ceiling_line_id',
    domain=[('year_type', '=', 'plus_1')],
    string="FY+1 Details"
    )
    
    details_plus_2_ids = fields.One2many(
        'budget.ceiling.details',
        'ceiling_line_id',
        domain=[('year_type', '=', 'plus_2')],
        string="FY+2 Details"
    )
    level = fields.Integer(default=0)

    accounts_control = fields.Boolean(default=False)
    has_children = fields.Boolean(compute="_compute_has_children")

    indent_name = fields.Char(compute="_compute_indent_name",string="Account Name")
    sequence = fields.Integer(default=10, string="Sequence")
    seq=fields.Integer(string="List No.")
    parent_line_id = fields.Many2one(
    'budget.ceiling.line',
    string="Parent Line"
        )
    remaining_amount = fields.Monetary(
        string="Remaining Amount",
        compute="_compute_remaining_amount",
        store=True
    )
    remaining_plus_1_amount = fields.Monetary(
    string="Remaining Amount FY+1",
    compute="_compute_remaining_amount",
    store=True
    )
    
    remaining_plus_2_amount = fields.Monetary(
        string="Remaining Amount FY+2",
        compute="_compute_remaining_amount",
        store=True
    )
    planned_amount=fields.Monetary(string="Planned Amount")
    fy_tier1_central=fields.Monetary(string="Tier1 Central")
    fy_tier1_local=fields.Monetary(string="Tier1 Local")
    plus_1_projected_amount = fields.Monetary(string="Projected Amount FY+1") 
    fy_1_tier1_central=fields.Monetary(string="Tier1 Central FY+1")
    fy_1_tier1_local=fields.Monetary(string="Tier1 Local FY+1")
    plus_2_projected_amount = fields.Monetary(string="Projected Amount FY+2")
    fy_2_tier1_central=fields.Monetary(string="Tier1 Central FY+2")
    fy_2_tier1_local=fields.Monetary(string="Tier1 Local FY+2")
    
    label_planned_amount = fields.Char(compute='_compute_fy_labels', store=False) 
    fy_tier1_central_label = fields.Char(compute='_compute_fy_labels', store=False)
    fy_tier1_local_label = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_1_projected_amount = fields.Char(compute='_compute_fy_labels', store=False)
    fy_1_tier1_central_label = fields.Char(compute='_compute_fy_labels', store=False)
    fy_1_tier1_local_label = fields.Char(compute='_compute_fy_labels', store=False)
    label_plus_2_projected_amount = fields.Char(compute='_compute_fy_labels', store=False)
    fy_2_tier1_central_label = fields.Char(compute='_compute_fy_labels', store=False)
    fy_2_tier1_local_label = fields.Char(compute='_compute_fy_labels', store=False)
    year_type = fields.Selection([
    ('current', 'Current'),
    ('plus_1', 'Plus 1'),
    ('plus_2', 'Plus 2'),
    ], default='current', string="Year Type")
    tier_layer = fields.Selection(
        related='ceiling_id.tier_layer',
        string='Tier Layer',
        store=True,
        readonly=True
    )
    
    # @api.depends('ceiling_id.fiscal_year_id')
    # def _compute_fy_labels(self):
    #     print("===============================fiscal")
    #     for rec in self:
    #         fy = rec.ceiling_id.fiscal_year_id
    #         year = None
    #         if fy:
    #             # Use date_from to get the fiscal year
    #             if fy.date_from:
    #                 year = fy.date_from.year
    #             elif fy.date_to:
    #                 year = fy.date_to.year

    #         rec.label_planned_amount = f"{year} Planned Amount" if year else "Planned Amount"
    #         rec.fy_tier1_central_label = f"{year} Tier 1 Central" if year else "Tier 1 Central"
    #         rec.fy_tier1_local_label = f"{year} Tier 1 Local" if year else "Tier 1 Local"
    #         rec.label_plus_1_projected_amount = f"{year + 1} Projected Amount" if year else "Projected Amount"
    #         rec.fy_1_tier1_central_label = f"{year + 1} Tier 1 Central" if year else "Tier 1 Central"
    #         rec.fy_1_tier1_local_label = f"{year + 1} Tier 1 Local" if year else "Tier 1 Local"
    #         rec.label_plus_2_projected_amount = f"{year + 2} Projected Amount" if year else "Projected Amount"
    #         rec.fy_2_tier1_central_label = f"{year + 2} Tier 1 Central" if year else "Tier 1 Central"
    #         rec.fy_2_tier1_local_label = f"{year + 2} Tier 1 Local" if year else "Tier 1 Local"


    @api.depends(
        'ceiling_id.fiscal_year_id.date_from',
        'ceiling_id.fiscal_year_id.date_to',
        'ceiling_id.tier_type_id.name',
        'ceiling_id.tier_layer'
    )
    def _compute_fy_labels(self):
        for rec in self:
            fy = rec.ceiling_id.fiscal_year_id
            tier_type = rec.ceiling_id.tier_type_id
            layer = rec.ceiling_id.tier_layer

            year = None
            if fy:
                if fy.date_from:
                    year = fy.date_from.year
                elif fy.date_to:
                    year = fy.date_to.year

            tier_code = tier_type.code if tier_type else _("Tier")
            layer_name = layer.capitalize() if layer else ""

            tier_label = f"{tier_code} {layer_name}".strip()

            # rec.label_planned_amount = (f"{year} Planned Amount" if year else _("Planned Amount"))
            rec.label_planned_amount = _("%s Planned Amount", year) if year else _("Planned Amount")
            rec.fy_tier1_central_label = (f"{year} {tier_label}" if year else tier_label)
            rec.fy_tier1_local_label = rec.fy_tier1_central_label
            # rec.label_plus_1_projected_amount = (f"{year + 1} Projected Amount" if year else _("Projected Amount"))
            rec.label_plus_1_projected_amount = _("%s Projected Amount", year + 1) if year else _("Projected Amount")
            rec.fy_1_tier1_central_label = (f"{year + 1} {tier_label}" if year else tier_label)
            rec.fy_1_tier1_local_label = rec.fy_1_tier1_central_label
            # rec.label_plus_2_projected_amount = (f"{year + 2} Projected Amount" if year else _("Projected Amount"))
            rec.label_plus_2_projected_amount = _("%s Projected Amount", year + 2) if year else _("Projected Amount")
            rec.fy_2_tier1_central_label = (f"{year + 2} {tier_label}" if year else tier_label)
            rec.fy_2_tier1_local_label = rec.fy_2_tier1_central_label

    @api.depends(
    'planned_amount',
    'plus_1_projected_amount',
    'plus_2_projected_amount',
    'details_ids.planned_amount',
    'details_plus_1_ids.planned_amount',
    'details_plus_2_ids.planned_amount',
    )
    def _compute_remaining_amount(self):
        for rec in self:
    
            # CURRENT YEAR
            current_total = sum(rec.details_ids.mapped('planned_amount') or [0.0])
            if rec.ceiling_id.tier_layer == 'central':
                rec.remaining_amount = rec.fy_tier1_central - current_total
            else:
                rec.remaining_amount = rec.fy_tier1_local - current_total

            # FY +1
            plus_1_total = sum(rec.details_plus_1_ids.mapped('planned_amount') or [0.0])
            if rec.ceiling_id.tier_layer == 'central':
                rec.remaining_plus_1_amount = rec.fy_1_tier1_central - plus_1_total
            else:
                rec.remaining_plus_1_amount = rec.fy_1_tier1_local - plus_1_total

            # FY +2
            plus_2_total = sum(rec.details_plus_2_ids.mapped('planned_amount') or [0.0])
            if rec.ceiling_id.tier_layer == 'central':
                rec.remaining_plus_2_amount = rec.fy_2_tier1_central - plus_2_total
            else:
                rec.remaining_plus_2_amount = rec.fy_2_tier1_local - plus_2_total

    @api.constrains(
        'remaining_amount',
        'remaining_plus_1_amount',
        'remaining_plus_2_amount'
    )
    def _check_remaining_amount_not_negative(self):
        for rec in self:
            tier_layer = rec.ceiling_id.tier_layer or 'central'

            if rec.remaining_amount < 0:
                raise ValidationError(_(
                    "Current Year allocation exceeded. "
                    "The Tier-1 %s ceiling has been surpassed by %.2f."
                ) % (
                    tier_layer.capitalize(),
                    abs(rec.remaining_amount)
                ))

            if rec.remaining_plus_1_amount < 0:
                raise ValidationError(_(
                    "FY +1 allocation exceeded. "
                    "The Tier-1 %s ceiling has been surpassed by %.2f."
                ) % (
                    tier_layer.capitalize(),
                    abs(rec.remaining_plus_1_amount)
                ))

            if rec.remaining_plus_2_amount < 0:
                raise ValidationError(_(
                    "FY +2 allocation exceeded. "
                    "The Tier-1 %s ceiling has been surpassed by %.2f."
                ) % (
                    tier_layer.capitalize(),
                    abs(rec.remaining_plus_2_amount)
                ))
            
    def _compute_indent_name(self):
        for rec in self:
            account = rec.account_id.with_context(show_parent_account=True)
            indent = ' ' * rec.level
            code = account.code or ''
            name = account.name or ''
            rec.indent_name = f"{indent}{code} {name}"

    def _compute_has_children(self):
        Account = self.env['account.account'].with_context(show_parent_account=True)
        for rec in self:
            rec.has_children = bool(Account.search_count([
                ('parent_id', '=', rec.account_id.id)
            ]))


    @api.depends('account_chapter_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.account_chapter_id:
                domain = [('parent_id', '=', rec.account_chapter_id.id)]
            else:
                domain = [('id', '=', False)] 
            rec.account_chapter_domain = json.dumps(domain)
            
            
    def action_load_child_accounts(self):
        pass
        # for line in self:

        #     if not line.account_id:
        #         continue

        #     ceiling = line.ceiling_id
        #     line.accounts_control = True

        #     child_accounts = self.env['account.account'].with_context(
        #         show_parent_account=True
        #     ).search([
        #         ('parent_id', '=', line.account_id.id)
        #     ])

        #     child_accounts = child_accounts.sorted(
        #         key=lambda acc: acc.chapter_group_id.sequence or 0
        #     )

        #     existing_accounts = ceiling.ceiling_line_ids.mapped('account_id').ids
        #     child_accounts = child_accounts.filtered(
        #         lambda acc: acc.id not in existing_accounts
        #     )

        #     if not child_accounts:
        #         continue

        #     ordered_lines = ceiling.ceiling_line_ids.sorted(
        #         key=lambda l: (l.seq, l.id)
        #     )

        #     # ✅ SAME AS PLANNING → RESET
        #     for idx, l in enumerate(ordered_lines):
        #         l.seq = idx + 1

        #     clicked_index = list(ordered_lines).index(line)
        #     lines_after = ordered_lines[clicked_index + 1:]

        #     offset = len(child_accounts)

        #     # ✅ SAME SHIFT
        #     for after_line in lines_after:
        #         after_line.seq += offset

        #     base_seq = line.seq + 1

        #     # ✅ INSERT
        #     for i, child in enumerate(child_accounts):
        #         self.env['budget.ceiling.line'].create({
        #             'ceiling_id': ceiling.id,
        #             'account_id': child.id,
        #             'account_chapter_id': child.chapter_group_id.id,
        #             'account_sub_chapter_id': child.account_chapter_id.id,
        #             'seq': base_seq + i,
        #             'parent_line_id': line.id,
        #             'level': line.level + 1,
        #             'planned_amount': 0.0,
        #         })

    def action_remove_child_accounts(self):
        pass
        # for line in self:
        #     ceiling = line.ceiling_id
        #     line.accounts_control = False

        #     all_lines = ceiling.ceiling_line_ids

        #     def get_all_children(parent):
        #         children = all_lines.filtered(
        #             lambda l: l.parent_line_id.id == parent.id
        #         )
        #         result = children
        #         for child in children:
        #             result |= get_all_children(child)
        #         return result

        #     child_lines = get_all_children(line)

        #     if not child_lines:
        #         continue

        #     if any(child.planned_amount != 0 for child in child_lines):
        #         raise ValidationError("Child accounts contain values!")

        #     child_lines.unlink()

        #     # ✅ MATCH PLANNING
        #     ordered_lines = ceiling.ceiling_line_ids.sorted(
        #         key=lambda l: (l.seq, l.id)
        #     )

        #     for idx, l in enumerate(ordered_lines):
        #         l.seq = (idx + 1) * 10
        
    def action_open_details(self):
        self.ensure_one()
        year_type = self.env.context.get('year_type', 'current')
        self.write({'year_type': year_type})
        return {
            "name": "Ceiling Line",
            "type": "ir.actions.act_window",
            "res_model": "budget.ceiling.line",
            "view_mode": "form",
            "res_id": self.id,
            "context": {
            'year_type': year_type
                },
            "target": "current",
            
        }
        
    def action_load_data(self):
        self.ensure_one()
    
        year_type = self.env.context.get('year_type', 'current')
    
        tier_type = self.ceiling_id.tier_type_id
        if not tier_type:
            return
    
        segments = self.env['account.analytic.account'].search([
            ('tier_type_id', '=', tier_type.id),
            ('block_entries', '=', False),
        ])
    
        #  Delete only selected year
        existing_lines = self.env['budget.ceiling.details'].search([
            ('ceiling_line_id', '=', self.id),
            ('year_type', '=', year_type)
        ])
        existing_lines.unlink()
    
        #  Prepare lines
        lines = []
        for seg in segments:
            lines.append((0, 0, {
                'segment1': seg.id,
                'planned_amount': 0.0,
                'year_type': year_type,
            }))
    
        #  FIELD MAP (VERY IMPORTANT)
        field_map = {
            'current': 'details_ids',
            'plus_1': 'details_plus_1_ids',
            'plus_2': 'details_plus_2_ids',
        }
    
        self.write({
            field_map[year_type]: lines
        })
    def action_export_file(self):
        self.ensure_one()
    
        year_type = self.env.context.get('year_type', 'current')  
    
        # Pick correct dataset
        if year_type == 'plus_1':
            details = self.details_plus_1_ids
            file_name = 'ceiling_details_plus_1.xlsx'
    
        elif year_type == 'plus_2':
            details = self.details_plus_2_ids
            file_name = 'ceiling_details_plus_2.xlsx'
    
        else:
            details = self.details_ids
            file_name = 'ceiling_details_current.xlsx'
    
        # Prepare data
        data = []
        for line in details:
            data.append({
                'Segment': line.segment1.name,
                'Planned Amount': line.planned_amount,
            })
    
        df = pd.DataFrame(data)
    
        output = io.BytesIO()
    
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df.to_excel(writer, index=False, sheet_name='Sheet1')
    
            workbook = writer.book
            worksheet = writer.sheets['Sheet1']
    
            worksheet.set_column('A:A', 30)
            worksheet.set_column('B:B', 20)
    
            amount_format = workbook.add_format({'num_format': '#,##0.00'})
            worksheet.set_column('B:B', 20, amount_format)
    
        file_data = base64.b64encode(output.getvalue())
    
        attachment = self.env['ir.attachment'].create({
            'name': file_name,  # dynamic filename
            'type': 'binary',
            'datas': file_data,
            'res_model': self._name,
            'res_id': self.id,
        })
    
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
        
    def action_open_import_wizard(self):
        self.ensure_one()
        year_type = self.env.context.get('year_type', 'current')
        return {
            'name': 'Import Ceiling Details',
            'type': 'ir.actions.act_window',
            'res_model': 'budget.ceiling.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_ceiling_line_id': self.id,
                'default_year_type': year_type,
            },
        }
    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        print("------------get_views--------")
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
        except Exception as e:
            return res
        user = self.env.user
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        for node in arch.xpath("//field"):
            field_name = node.get("name")
            if not field_name or not field_name.startswith("segment"):
                continue

            segment_num = ''.join(filter(str.isdigit, field_name))
            if not segment_num:
                continue

            plan = self.env['account.analytic.plan'].search([('segments', '=', field_name)], limit=1)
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

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False),('tier_type_id','=', tier_type_id)]")
            else:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False),('tier_type_id','=', tier_type_id)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')
        
        return res
        
        
        
class BudgetCeilingDetails(models.Model):
    _name = 'budget.ceiling.details'
    _description = 'Budget Ceiling Details'

    ceiling_line_id = fields.Many2one(
        'budget.ceiling.line',
        string="Budget Ceiling Line",
        ondelete='cascade',
        
    )
    tier_type_id = fields.Many2one(
        related='ceiling_line_id.ceiling_id.tier_type_id',
        store=True
    )
    segment1 = fields.Many2one(
        'account.analytic.account',
        string="Segment1"
    )

    planned_amount = fields.Monetary(
        string="Planned Amount",
        
    )

    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        related='ceiling_line_id.company_id.currency_id',
        store=True,
        readonly=True
    )

    company_id = fields.Many2one(
        'res.company',
        related='ceiling_line_id.company_id',
        store=True,
        readonly=True
    )
    
    year_type = fields.Selection([
        ('current', 'Current'),
        ('plus_1', 'Plus 1'),
        ('plus_2', 'Plus 2'),
    ], default='current',store=True)
    @api.constrains('planned_amount', 'ceiling_line_id')
    def _check_planned_amount(self):
        for rec in self:
            if rec.ceiling_line_id and rec.planned_amount > rec.ceiling_line_id.planned_amount:
                raise ValidationError(
                    "Planned Amount cannot be greater than Ceiling Planned Amount."
                )

        

    """@api.constrains('segment1', 'ceiling_line_id')
    def _check_unique_segment(self):
        for rec in self:
            if not rec.segment1 or not rec.ceiling_line_id:
                continue
    
            existing = self.search([
                ('ceiling_line_id', '=', rec.ceiling_line_id.id),
                ('segment1', '=', rec.segment1.id),
                ('id', '!=', rec.id)
            ], limit=1)
    
            if existing:
                raise ValidationError(
                    f"Segment '{rec.segment1.name}' already exists for this Budget Ceiling Line."
                )  """

    