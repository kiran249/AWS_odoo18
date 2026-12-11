from odoo import api, fields, models, _
import pytz

class HistoryMove(models.Model):
    _name = "history.move"
    _description = "Moves History"
    
    
    move_id=fields.Many2one('account.move',string="Account")
    sequence = fields.Integer(string="Sequence")
    requested_by = fields.Many2one('res.users', string="Requested by")
    description = fields.Char(string="Description")
    status = fields.Selection([
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('forwarded','Forwarded'),
        ('returned','Returned'),
        ('escalated','Escalated')
        
    ], string="Status")
    todo_by = fields.Many2one('res.users', string="Todo by")
    done_by = fields.Many2one('res.users', string="Done by")
    validation_date = fields.Datetime(string="Date")
    comment=fields.Char(string="Comment")
    # partner_id=fields.Many2one('res.partner',string="Partner")
    # user_id=fields.Many2one('res.users',string="Users")
    
    validation_date_formatted = fields.Char(
        string=" Validation Date",
        compute="_compute_validation_date_formatted",
       
    )
    
    
    @api.depends_context("tz")
    def _compute_validation_date_formatted(self):
        timezone = self._context.get("tz") or self.env.user.partner_id.tz or "UTC"
    
        for rec in self:
            if not rec.validation_date:
                rec.validation_date_formated = False
                continue

            validation_date_utc = pytz.timezone("UTC").localize(rec.validation_date)
            validation_date_tz = validation_date_utc.astimezone(
                pytz.timezone(timezone)
            )
            rec.validation_date_formatted = validation_date_tz.replace(tzinfo=None)
            
    
    
    
    