from odoo import api, fields, models, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


class PlanningCalendar(models.Model):
    _name = 'planning.calendar'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Planning Calendar'

    name = fields.Char(string='Name', required=True)
    fiscal_year_id = fields.Many2one('account.fiscal.year', string='Fiscal Year',required=True)
    date_from = fields.Date(string='Procurement Plan Start Date', required=True,
        help='Start Date, included in the fiscal year.')
    date_to = fields.Date(string='Procurement Plan End Date', required=True,
        help='Ending Date, included in the fiscal year.')
    review_end_date = fields.Date(string='Review End Date', required=True,
        help='Review End Date for Corresponding Officers.')
    update_end_date = fields.Date(
        string='Procurement Plan Update End Date',
        help="Last day approved plans of this calendar can be revised. Must be "
             "after the Review End Date and within the fiscal year. Empty means "
             "no limit.")
    company_id = fields.Many2one('res.company', string='Company', required=True,
        default=lambda self: self.env.company)
    
    
    code = fields.Char('Code',required=True, tracking=True,default='/')
    state = fields.Selection(
        [('draft', 'Draft'),
         ('open', 'Open'),('done', 'Closed'),('archived','Archived')],
        'Status', readonly=True, default='draft', tracking=True)
    line_ids = fields.One2many(
        'planning.calendar.line',
        'planning_calendar_id',
        string='Lines'
        )
    planning_trigger_sent = fields.Boolean(
        string='Planning Kick-off Notified', default=False, copy=False,
        help='Set once the responsible officers have been notified to start '
             'the Annual Procurement Plan for this open planning window (SCM.P01.1).')

    def open(self):
        for rec in self:
            other_open_records = self.search([
            ('id', '!=', rec.id),
            ('state', '=', 'open')
        ])
        other_open_records.set_to_draft()
        rec.state = 'open'

    def set_to_draft(self):
        for rec in self:
            # Re-open should re-notify officers, so clear the kick-off flag.
            rec.write({'state': 'draft', 'planning_trigger_sent': False})

    @api.model
    def _cron_trigger_annual_planning(self):
        """SCM.P01.1 - When a planning window is open and active, notify the
        responsible officers (Planning Calendar lines) to open/create their
        Annual Procurement Plan. Runs daily; each open window notifies once."""
        today = fields.Date.today()
        calendars = self.search([
            ('state', '=', 'open'),
            ('planning_trigger_sent', '=', False),
            ('date_from', '<=', today),
            ('date_to', '>=', today),
        ])
        for cal in calendars:
            users = cal.line_ids.mapped('resposible_user_id')
            for user in users:
                cal.activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary=_("Start Annual Procurement Plan"),
                    note=_("The planning window '%s' is open (until %s). "
                           "Please create your Annual Procurement Plan.")
                    % (cal.name, cal.date_to),
                    user_id=user.id,
                    date_deadline=cal.date_to,
                )
            if users:
                cal.message_post(
                    body=_("Annual planning kick-off notified to responsible officers."))
            cal.planning_trigger_sent = True
            
    def done(self):
        for rec in self:
            rec.write({'state':'archived'}) 

    @api.constrains('line_ids')
    def _check_duplicate_documents(self):
        for rec in self:
            seen = set()

            for line in rec.line_ids:
                if not line.record_ref or not line.model_name:
                    continue

                key = (line.model_name, line.record_ref)

                if key in seen:
                    raise ValidationError(_(
                        "Duplicate documents are not allowed in the Planning Calendar."
                    ))

                seen.add(key)       
    
    @api.constrains('fiscal_year_id', 'date_from', 'date_to', 'review_end_date')
    def _check_planning_dates(self):
        today = fields.Date.today()
        # Setting "Allow Current-Year Planning Calendar": the dates may fall
        # inside the fiscal year being planned, up to its end date.
        current_year_allowed = self.env['ir.config_parameter'].sudo().get_param(
            'tbip_ifmis_procurement.allow_current_year_planning')
        for record in self:
            if not record.fiscal_year_id:
                continue
            fiscal_start = record.fiscal_year_id.date_from
            fiscal_end = record.fiscal_year_id.date_to
            # 1. All dates must be before Fiscal Year start date (or, when
            #    current-year planning is allowed, on or before its end date)
            for date_field, label in [
                (record.date_from, _("Procurement Plan Start Date")),
                (record.date_to, _("Procurement Plan End Date")),
                (record.review_end_date, _("Review End Date")),
            ]:
                if not date_field:
                    continue
                if current_year_allowed:
                    if fiscal_end and date_field > fiscal_end:
                        raise ValidationError(_(
                            "%s must be on or before the Fiscal Year end date (%s)."
                        ) % (label, fiscal_end))
                elif fiscal_start and date_field >= fiscal_start:
                    raise ValidationError(_(
                        "%s must be before the Fiscal Year start date (%s)."
                    ) % (label, fiscal_start))
            # 2. (removed) dates earlier than today are now allowed.
            # 3. End Date > Start Date
            if (
                record.date_from
                and record.date_to
                and record.date_to <= record.date_from
            ):
                raise ValidationError(_(
                    "Procurement Plan End Date must be greater than Procurement Plan Start Date."
                ))
            # 4. Review End Date > End Date
            if (
                record.date_to
                and record.review_end_date
                and record.review_end_date <= record.date_to
            ):
                raise ValidationError(_(
                    "Review End Date must be greater than Procurement Plan End Date."
                ))

    @api.constrains('update_end_date', 'review_end_date', 'fiscal_year_id')
    def _check_update_end_date(self):
        for record in self:
            end = record.update_end_date
            if not end:
                continue
            if record.review_end_date and end <= record.review_end_date:
                raise ValidationError(_(
                    "Procurement Plan Update End Date must be after the Review End Date (%s)."
                ) % record.review_end_date)
            fy = record.fiscal_year_id
            if fy.date_to and end > fy.date_to:
                raise ValidationError(_(
                    "Procurement Plan Update End Date must be within fiscal year "
                    "%(fy)s (on or before %(to)s)."
                ) % {'fy': fy.name, 'to': fy.date_to})


    @api.constrains('fiscal_year_id', 'date_from', 'date_to')
    def _check_date_range_overlap(self):
        for record in self:
            if not (record.fiscal_year_id and record.date_from and record.date_to):
                continue

            overlapping = self.search([
                ('id', '!=', record.id),
                ('fiscal_year_id', '=', record.fiscal_year_id.id),
                ('date_from', '<=', record.date_to),
                ('date_to', '>=', record.date_from),
            ], limit=1)

            if overlapping:
                raise ValidationError(_(
                    "You cannot create overlapping Planning Calendars for the same Fiscal Year.\n"
                    "Another Planning Calendar exists in this period."
                ))
            
    def action_populate_records(self):
        """
        For each line that has a model selected (and no record yet),
        find the record in that model belonging to the same fiscal year
        and populate record_ref automatically.
        """
        self.ensure_one()
        if not self.fiscal_year_id:
            raise ValidationError(_("Please select a Fiscal Year before populating records."))
        if not self.line_ids:
            raise ValidationError(_("Please add at least one line before populating records."))
        fiscal_year = self.fiscal_year_id
        print("streee")
        # single_fy_models = {
        #     'procurement.plan',
        #     'procurement.plan.consolidated'
        # }
        # for line in self.line_ids:
        #     if not line.model_id:
        #         continue
        #     model_name = line.model_id.model      
            
            
class PlanningCalendarLine(models.Model):
    _name = 'planning.calendar.line'
    _description = 'Planning Calendar Line'
    _order = 'sequence'

    planning_calendar_id = fields.Many2one(
        'planning.calendar',
        string='Calendar',
        ondelete='cascade'
    )
    sequence=fields.Integer(string="Sequence",default=1)
    seq=fields.Integer(string="Seq")
    operation = fields.Char(string='Activity')
    model_name = fields.Char()
    model_id=fields.Many2one('ir.model',string="Model")
    model = fields.Char(
       related="model_id.model",
        store=True,
        index=True,
        string="Models"
    )
    record_ref = fields.Many2oneReference(
        string="Document",
        model_field="model_name"
    )

    deadline_date = fields.Datetime(string='Due Date')
    start_date = fields.Datetime(string='Start Date')
    resposible_user_id = fields.Many2one('res.users',string='Responsible To')
    escalate_user_id = fields.Many2one('res.users',string='Escalation To')
    lock_date = fields.Datetime(string='Escalation Deadline')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved')], readonly=True,string="Status")
      
    @api.onchange('model_id')
    def _onchange_model_id(self):
        for rec in self:
            rec.model_name = rec.model_id.model if rec.model_id else False
            rec.record_ref = False
            rec.state = False 