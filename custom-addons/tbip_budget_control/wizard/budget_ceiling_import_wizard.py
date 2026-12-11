from odoo import models, fields
import base64
import io
from openpyxl import load_workbook
from odoo.exceptions import ValidationError


class BudgetCeilingImportWizard(models.TransientModel):
    _name = 'budget.ceiling.import.wizard'
    _description = 'Import Ceiling Details from Excel'

    ceiling_line_id = fields.Many2one(
        'budget.ceiling.line',
        string="Ceiling Line",
        required=True,
    )

    template = fields.Binary(string="Upload Excel File", required=True)
    template_name = fields.Char()
    year_type = fields.Selection([
        ('current', 'Current'),
        ('plus_1', 'Plus 1'),
        ('plus_2', 'Plus 2'),
    ])
    
    def action_import(self):
        self.ensure_one()
    
        file_data = base64.b64decode(self.template)
        wb = load_workbook(io.BytesIO(file_data), data_only=True)
        ws = wb.active
    
        ceiling_line = self.ceiling_line_id
        year_type = self.year_type  
    
        header = [str(cell.value).strip().lower() if cell.value else '' for cell in ws[1]]
    
        if 'segment' not in header or 'planned amount' not in header:
            raise ValidationError("File must contain 'Segment' and 'Planned Amount'")
    
        seg_idx = header.index('segment')
        amt_idx = header.index('planned amount')
    
        for row_idx in range(2, ws.max_row + 1):
            row = [cell.value for cell in ws[row_idx]]
    
            if not any(row):
                break
    
            segment_name = str(row[seg_idx] or '').strip()
    
            try:
                amount = float(row[amt_idx] or 0)
            except Exception:
                raise ValidationError(f"Invalid amount at row {row_idx}")
    
            if not segment_name:
                continue
    
            segment = self.env['account.analytic.account'].search([
                ('name', '=', segment_name)
            ], limit=1)
    
            if not segment:
                raise ValidationError(f"Segment not found at row {row_idx}: {segment_name}")
    
            #  FIX: include year_type
            existing = self.env['budget.ceiling.details'].search([
                ('ceiling_line_id', '=', ceiling_line.id),
                ('segment1', '=', segment.id),
                ('year_type', '=', year_type),   
            ], limit=1)
    
            if existing:
                existing.planned_amount = amount
            else:
                self.env['budget.ceiling.details'].create({
                    'ceiling_line_id': ceiling_line.id,
                    'segment1': segment.id,
                    'planned_amount': amount,
                    'year_type': year_type,   
                })
    
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Success',
                'message': f'Import completed for {year_type}',
                'type': 'success',
            }
        }