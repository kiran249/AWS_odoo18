from odoo import models, fields, api, _
from odoo.exceptions import UserError,ValidationError
import pytz
from datetime import datetime
from odoo.tools.safe_eval import safe_eval


class BudgetCalendar(models.Model):
    _name = 'budget.calendar'
    _description = 'Budget Calendar'
    _inherit = ['mail.thread','statusbar.time.mixin', 'auth.document.mixin']
    
    
    
    name = fields.Char(
        string='Reference',
        copy=False,
        readonly=True,
        default=lambda self: _('New')
    )

    fiscal_year_id = fields.Many2one('account.fiscal.year', required=True)
    from_date = fields.Datetime(required=True)
    to_date = fields.Datetime(required=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'Pending Approval'),
        ('approved', 'Approved')
    ], default='draft', tracking=True,string="Status")

    line_ids = fields.One2many(
        'budget.calendar.line',
        'calendar_id',
        string='Lines'
    )

    FISCAL_YEAR_FIELD_MAP = {
        'budget.planning':    [('fiscal_year_id', '=', None)],
        'budget.ceiling':     [('fiscal_year_id', '=', None)],
        'budget.preparation': [('fiscal_year_id', '=', None)],
        'budget.budget':      [('fiscal_year_id', '=', None)],
        'budget.plan':        None,
    }


    
    def action_copy_previous_year_lines(self):
        self.ensure_one()

        if not self.fiscal_year_id:
            raise ValidationError(_("Please select a Fiscal Year first."))

        if self.line_ids:
            raise ValidationError(_(
                "This calendar already has lines. Please remove them first if "
                "you want to copy lines from the previous year's calendar."
            ))

        current_fy = self.fiscal_year_id

        previous_fy = self.env['account.fiscal.year'].search([
            ('date_to', '<', current_fy.date_from),
        ], order='date_to desc', limit=1)

        if not previous_fy:
            raise ValidationError(_("No previous Fiscal Year found."))

        previous_calendar = self.search([
            ('fiscal_year_id', '=', previous_fy.id),
        ], order='id desc', limit=1)

        if not previous_calendar:
            raise ValidationError(_(
                "No Budget Calendar found for the previous Fiscal Year (%s)."
            ) % previous_fy.name)

        if not previous_calendar.line_ids:
            raise ValidationError(_(
                "The previous year's Budget Calendar (%s) has no lines to copy."
            ) % previous_calendar.name)

        new_lines_vals = []
        for line in previous_calendar.line_ids.sorted('sequence'):
            new_lines_vals.append((0, 0, {
                'sequence': line.sequence,
                'seq': line.seq,
                'operation': line.operation,
                'model_id': line.model_id.id,
                'model_name': line.model_name,
                'definition_domain': line.definition_domain,
                'show_in_circular': line.show_in_circular,
                'resposible_user_id': line.resposible_user_id.id,
                'escalate_user_id': line.escalate_user_id.id,
                'record_ref': line.record_ref,
                'deadline_date': line.deadline_date,
                'start_date': line.start_date,
                'lock_date': line.lock_date,
                'first_request_approval_date': line.first_request_approval_date,
                'final_approved_date': line.final_approved_date,
                'first_request_approval_date_convert': line.first_request_approval_date_convert,
                'final_approved_date_convert': line.final_approved_date_convert,
                'state': line.state,
                'circular_id': line.circular_id.id,
            }))

        self.write({'line_ids': new_lines_vals})

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Success"),
                "message": _("Copied %d line(s) from %s.") % (len(new_lines_vals), previous_calendar.name),
                "type": "success",
                "next": {
                    "type": "ir.actions.client",
                    "tag": "soft_reload",
                },
            }
        }
    
    
    def _to_utc_from_ist(self, dt):
        """If validation_date is stored as IST naive datetime, convert to UTC."""
        if not dt:
            return False
        ist = pytz.timezone('Asia/Kolkata')
        # Treat the naive dt as IST, convert to UTC
        dt_ist = ist.localize(dt)
        dt_utc = dt_ist.astimezone(pytz.utc).replace(tzinfo=None)
        return dt_utc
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

        single_fy_models = {
            'budget.planning',
            'budget.ceiling',
            'budget.preparation',
            'budget.budget',
            'budget.strategic.ceiling',
            'budget.ceiling.tier1',
            'budget.ceiling.tier2',
            
        }

        for line in self.line_ids:
            if not line.model_id:
                continue

            model_name = line.model_id.model

            if model_name not in single_fy_models and model_name != 'budget.plan':
                continue

            if model_name in single_fy_models:
                domain = [('fiscal_year_id', '=', fiscal_year.id)]
            elif model_name == 'budget.plan':

                domain = [
                    ('from_fiscal_year_id', '<=', fiscal_year.id),
                    ('to_fiscal_year', '>=', fiscal_year.id),
                ]
            # Merge with user-defined domain from the line
            if line.definition_domain:
                user_domain = safe_eval(line.definition_domain)
               
                domain = domain + user_domain
                
            record = self.env[model_name].search(domain, limit=1)

            if record:
                line.record_ref = record.id
                
                # if hasattr(record, 'state') and record.state:
                #     line.state = record.state
                if hasattr(record, 'move_history_ids') and record.move_history_ids:
                    first_request = record.move_history_ids.filtered(
                        lambda h: h.description and 'Requested for Approval' in h.description
                    ).sorted(key=lambda h: h.validation_date or '')
    
                    if first_request:
                        print("=============================",first_request[0].validation_date_formatted)
                        line.first_request_approval_date_convert = first_request[0].validation_date_formatted
                        print("=============================st",line.first_request_approval_date)
                    # --- Final Approval Date ---
                    # Pick the latest history entry where status is 'Approved'
                    approved_entries = record.move_history_ids.filtered(
                        lambda h: h.status == 'approved'
                    ).sorted(key=lambda h: h.validation_date or '')
    
                    if approved_entries:
                        line.final_approved_date_convert = approved_entries[-1].validation_date_formatted
    
    
    def _is_weekend(self, dt):
        """A day is 'weekend' if the company's default working schedule
        (resource.calendar) has no attendance (shift) line for that weekday."""
        if not dt:
            return False

        company = self.company_id if 'company_id' in self._fields and self.company_id else self.env.company
        calendar = company.resource_calendar_id
        if not calendar:
            return False

        d = dt.date() if hasattr(dt, 'date') else dt
        weekday_str = str(d.weekday())

        has_attendance = bool(calendar.attendance_ids.filtered(
            lambda a: a.dayofweek == weekday_str
        ))
        return not has_attendance


    @api.onchange('from_date', 'to_date')
    def _onchange_check_public_holiday(self):
        PublicHoliday = self.env['calendar.public.holiday']
        for date_field, label in (('from_date', 'Start Date'), ('to_date', 'End Date')):
            dt = self[date_field]
            if not dt:
                continue

            if self.fiscal_year_id:
                fy_bound = (
                    self.fiscal_year_id.date_from
                    if date_field == 'from_date'
                    else self.fiscal_year_id.date_to
                )
                if fy_bound and dt.date() == fy_bound:
                    continue

            if PublicHoliday.is_public_holiday(dt.date(), partner_id=self.env.company.partner_id.id):
                raise ValidationError(_("%s falls on a public holiday.") % label)

            if self._is_weekend(dt):
                raise ValidationError(_("%s falls on a weekend.") % label)
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('budget.calendar') or _('New')
        return super().create(vals_list)
    
    @api.onchange('line_ids')
    def _onchange_resequence_lines(self):
        for idx, line in enumerate(self.line_ids.sorted('sequence'), start=1):
            line.sequence = idx
    
    @api.onchange('fiscal_year_id')
    def _onchange_fiscal_year_id(self):
        for rec in self:
            if rec.fiscal_year_id:
                rec.from_date = rec.fiscal_year_id.date_from
                rec.to_date = rec.fiscal_year_id.date_to
            else:
                rec.from_date = False
                rec.to_date = False
    def action_refresh_line_states(self):
        """Recompute the status of all calendar lines on demand."""
        self.ensure_one()
        self.line_ids._compute_state()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Status Refreshed"),
                "message": _("Line statuses have been recomputed."),
                "type": "success",
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }


    
class BudgetCalendarLine(models.Model):
    _name = 'budget.calendar.line'
    _description = 'Budget Calendar Line'
    _order = 'sequence'

    calendar_id = fields.Many2one(
        'budget.calendar',
        string='Calendar',
        ondelete='cascade'
    )

    sequence=fields.Integer(string="Sequence",default=1)
    seq=fields.Integer(string="Seq")

    operation = fields.Char(string='Activity')

    
    model_name = fields.Char()
    model_id=fields.Many2one('ir.model',string="Model")
    definition_domain = fields.Char()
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
    show_in_circular = fields.Boolean(string='Show in Circular')
    resposible_user_id = fields.Many2one('res.users',string='Responsible To')
    escalate_user_id = fields.Many2one('res.users',string='Escalation To')
    lock_date = fields.Datetime(string='Escalation Deadline')
    first_request_approval_date = fields.Datetime(string='Actual Start Date')
    final_approved_date = fields.Datetime(string='Actual End Date')
    first_request_approval_date_convert = fields.Char(string='Actual Approval Date')
    final_approved_date_convert = fields.Char(string='Actual Approved Date')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending_approval', 'In Progress'),
        ('approved', 'Completed'),
        ('confirm', 'Completed'),
    ], string="Status", store=True, readonly=True, compute="_compute_state")

    @api.depends('record_ref', 'model_name', 'model_id')
    def _compute_state(self):
        approved_states = ('approved', 'confirm', 'validate', 'done')
        for line in self:
            model_name = line.model_name or (line.model_id.model if line.model_id else False)
            if not model_name or model_name not in self.env:
                line.state = 'draft'
                continue
            Model = self.env[model_name].sudo()
            if 'state' not in Model._fields:
                line.state = 'draft'
                continue
            if line.record_ref:
                record = Model.browse(line.record_ref).exists()
                rec_state = record.state if record else False
                if rec_state in approved_states:
                    line.state = 'approved'
                elif rec_state == 'pending_approval':
                    line.state = 'pending_approval'
                else:
                    line.state = 'draft'
                continue
            # --- Case B: no document mapped -> aggregate via read_group ----
            groups = Model.read_group([], ['state'], ['state'])
            counts = {g['state']: g['state_count'] for g in groups}
            total = sum(counts.values())
            if not total:
                line.state = 'draft'
                continue
            approved_count = sum(c for s, c in counts.items() if s in approved_states)
            if approved_count == total:
                line.state = 'approved'
            elif counts.get('pending_approval'):
                line.state = 'pending_approval'
            else:
                line.state = 'draft'

    circular_id = fields.Many2one(
        'budget.circular',
        string='Budget Circular',
        readonly=True,
    )
    
    
    def unlink(self):
        calendars = self.mapped('calendar_id')
        res = super().unlink()
        for calendar in calendars:
            for idx, line in enumerate(calendar.line_ids.sorted('sequence'), start=1):
                line.sequence = idx
        return res
    
    def action_open_calendar_line_form(self):
        self.ensure_one()
        if self.model_id:
            self.sudo().write({'model_name': self.model_id.model})
        return {
            'type': 'ir.actions.act_window',
            'name': 'Budget Calendar Line',
            'res_model': 'budget.calendar.line',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }
    @api.onchange('model_id')
    def _onchange_model_id(self):
        for rec in self:
            rec.model_name = rec.model_id.model if rec.model_id else False
            rec.record_ref = False
            # rec.state = False

    def _is_weekend(self, dt):
        if not dt:
            return False

        company = self.env.company
        calendar = company.resource_calendar_id
        if not calendar:
            return False

        d = dt.date() if hasattr(dt, 'date') else dt
        weekday_str = str(d.weekday())

        has_attendance = bool(calendar.attendance_ids.filtered(
            lambda a: a.dayofweek == weekday_str
        ))
        return not has_attendance

    @api.onchange('start_date', 'deadline_date')
    def _onchange_check_public_holiday(self):
        PublicHoliday = self.env['calendar.public.holiday']
        for date_field, label in (('start_date', 'Start Date'), ('deadline_date', 'Due Date')):
            dt = self[date_field]
            if not dt:
                continue

            if PublicHoliday.is_public_holiday(dt.date(), partner_id=self.env.company.partner_id.id):
                raise ValidationError(_("%s falls on a public holiday.") % label)

            if self._is_weekend(dt):
                raise ValidationError(_("%s falls on a weekend.") % label)

    
    def action_notify_overdue(self):
        """Notify the responsible user if the due date is past, or the
        escalation user if the escalation deadline is also past. Only one
        notification per line; escalation wins when both are past."""
        self.ensure_one()
        if self.state in ('approved', 'confirm'):
            raise UserError(_("This line is already approved/confirmed."))

        now = fields.Datetime.now()
        due_passed = self.deadline_date and self.deadline_date < now
        esc_passed = self.lock_date and self.lock_date < now

        if esc_passed and self.escalate_user_id:
            subject = _("Budget Calendar — Escalation")
            body = _(
                "Activity %s has crossed its escalation deadline."
                "Escalation Deadline: %sEscalation To: %s"
            ) % (self.operation or '-', self.lock_date, self.escalate_user_id.name)
            partner_ids = self.escalate_user_id.partner_id.ids
            notified = self.escalate_user_id.name
        elif due_passed and self.resposible_user_id:
            subject = _("Budget Calendar — Overdue")
            body = _(
                "Activity %s is overdue."
                "Due Date: %sResponsible: %s"
            ) % (self.operation or '-', self.deadline_date, self.resposible_user_id.name)
            partner_ids = self.resposible_user_id.partner_id.ids
            notified = self.resposible_user_id.name
        else:
            raise UserError(_("Nothing to notify: due date hasn't passed "
                            "or no user is set."))

        self.calendar_id.message_post(
            subject=subject,
            body=body,
            partner_ids=partner_ids,
            subtype_xmlid='mail.mt_comment',
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Notification sent"),
                "message": _("Notified %s") % notified,
                "type": "success",
            },
        }

    @api.model
    def _cron_notify_overdue(self):
        """Scheduled action: notify responsible/escalation users for overdue lines."""
        now = fields.Datetime.now()
        lines = self.search([
            ('calendar_id.state', '=', 'draft'),
            ('state', 'not in', ('approved', 'confirm')),
            '|',
            '&', ('deadline_date', '!=', False), ('deadline_date', '<', now),
            '&', ('lock_date', '!=', False), ('lock_date', '<', now),
        ])
        for line in lines:
            try:
                line.action_notify_overdue()
            except UserError:
                continue
    