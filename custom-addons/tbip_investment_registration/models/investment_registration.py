import os
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from dateutil.relativedelta import relativedelta

MAX_TEXT_LENGTH = 250
MAX_FILE_SIZE_MB = 128
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".xls", ".xlsx", ".csv"}



class InvestmentRegistration(models.Model):
    _name = 'investment.registration'
    _description = 'Investment Registration'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Investment ID',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        tracking=True,
    )
    investment_date = fields.Date(
        string='Date',
        tracking=True,
        default=fields.Date.context_today,
    )
    psu_agency_id = fields.Many2one(
        'psu.government.agency',
        string='PSU / Government Agency',
        tracking=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Investment Currency',
        tracking=True,
        default=lambda self: self.env.company.currency_id,
    )
    amount = fields.Monetary(
        string='Investment Amount',
        currency_field='currency_id',
        tracking=True,
    )
    duration = fields.Integer(
        string='Duration',
        tracking=True,
        help='Duration of the investment in months.',
    )
    duration_unit = fields.Selection(
        [
            ('days', 'Days'),
            ('months', 'Months'),
            ('years', 'Years'),
        ],
        string='Duration Unit',
        default='months',
        tracking=True,
    )
    redemption_date = fields.Date(
        string='Redemption Date',
        tracking=True,
    )
    remarks = fields.Text(
        string='Remarks',
        translate=True,
        tracking=True,
    )
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'investment_registration_attachment_rel',
        'investment_id',
        'attachment_id',
        string='Supporting Documents',
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pending_approval', 'Pending Approval'),
            ('approved', 'Approved'),
        ],
        string='Status',
        default='draft',
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    investment_type_id = fields.Many2one(
        'investment.type',
        string='Investment Type',
        tracking=True,
    )
    investment_account_id = fields.Many2one(
        'account.account',
        string='Investment Account',
        related='investment_type_id.account_id',
        store=True,
        readonly=True,
    )
    external_code = fields.Char(
        string="External Ref",
        tracking=True,
    )
    justification = fields.Text(
        string="Justification",
        translate=True,
    )
    justification_file = fields.Binary(
        string="Justification Attachment",
        attachment=True,
    )
    justification_file_filename = fields.Char(
        string="Justification Filename",
    )
    investment_start_date = fields.Date(
        string="Investment Start Date",
        tracking=True,
    )
    investment_status = fields.Selection(
        [
            ('active', 'Active'),
            ('closed', 'Closed'),
        ],
        string='Investment Status',
        default='active',
        tracking=True,
    )
    change_history_ids = fields.One2many(
        'investment.registration.history',
        'investment_id',
        string='Change History',
        readonly=True,
    )
    redemption_reminder_sent = fields.Boolean(
        string='Redemption Reminder Sent',
        default=False,
        copy=False,
        readonly=True,
    )
    interest_rate = fields.Float(
        string='Interest Rate (%)',
        digits=(16, 4),
        tracking=True,
        help='Annual interest rate applicable to the investment.',
    )
    interest_calculation_method = fields.Selection(
        [
            ('simple', 'Simple Interest'),
            ('compound', 'Compound Interest'),
        ],
        string='Interest Calculation Method',
        default='simple',
        required=True,
        tracking=True,
    )
    expected_return = fields.Monetary(
        string='Expected Actual Return',
        currency_field='currency_id',
        compute='_compute_expected_return',
        store=True,
        tracking=True,
        help='Expected interest earned, excluding the principal investment amount.',
    )
    return_frequency = fields.Selection(
        [
            ('monthly', 'Monthly'),
            ('quarterly', 'Quarterly'),
            ('half_yearly', 'Half-Yearly'),
            ('annually', 'Annually'),
        ],
        string='Return Frequency',
        
        tracking=True,
    )
    investment_conditions = fields.Text(
        string='Investment Conditions',
        translate=True,
        tracking=True,
        help='Terms, conditions, and other restrictions applicable to the investment.',
    )
    expected_periodic_return = fields.Monetary(
        string='Expected Return Per Period',
        currency_field='currency_id',
        compute='_compute_expected_periodic_return',
        store=True,
        tracking=True,
        help='Expected interest amount for the selected return frequency.',
    )

    @api.depends(
        'amount',
        'interest_rate',
        'interest_calculation_method',
        'duration',
        'duration_unit',
    )
    def _compute_expected_return(self):
        for record in self:
            record.expected_return = 0.0

            if (
                record.amount <= 0
                or record.interest_rate < 0
                or record.duration <= 0
            ):
                continue

            if record.duration_unit == 'days':
                duration_years = record.duration / 365.0
            elif record.duration_unit == 'months':
                duration_years = record.duration / 12.0
            elif record.duration_unit == 'years':
                duration_years = float(record.duration)
            else:
                continue

            annual_rate = record.interest_rate / 100.0

            if record.interest_calculation_method == 'simple':
                total_return = (
                    record.amount
                    * annual_rate
                    * duration_years
                )
            elif record.interest_calculation_method == 'compound':
                total_return = record.amount * (
                    (1 + annual_rate) ** duration_years
                    - 1
                )
            else:
                continue

            record.expected_return = record.amount + total_return

    @api.depends(
        'amount',
        'interest_rate',
        'interest_calculation_method',
        'duration',
        'duration_unit',
        'return_frequency',
    )
    def _compute_expected_periodic_return(self):
        periods_per_year = {
            'monthly': 12,
            'quarterly': 4,
            'half_yearly': 2,
            'annually': 1,
        }

        for record in self:
            record.expected_periodic_return = 0.0

            if (
                record.amount <= 0
                or record.interest_rate < 0
                or record.duration <= 0
            ):
                continue

            if record.duration_unit == 'days':
                duration_years = record.duration / 365.0
            elif record.duration_unit == 'months':
                duration_years = record.duration / 12.0
            elif record.duration_unit == 'years':
                duration_years = float(record.duration)
            else:
                continue

            annual_rate = record.interest_rate / 100.0

            periods = periods_per_year.get(record.return_frequency)
            if not periods:
                continue

            if record.interest_calculation_method == 'simple':
                total_return = (
                    record.amount
                    * annual_rate
                    * duration_years
                )
            elif record.interest_calculation_method == 'compound':
                total_return = (
                    record.amount
                    * ((1 + annual_rate) ** duration_years - 1)
                )
            else:
                continue

            number_of_periods = duration_years * periods

            if number_of_periods <= 0:
                continue

            if number_of_periods < 1:
                record.expected_periodic_return = total_return
            else:
                record.expected_periodic_return = (
                    total_return / number_of_periods
                )

    @api.model
    def _binary_size(self, value):
        if not value:
            return 0
        if isinstance(value, str):
            value = value.encode()
        return len(value) * 3 // 4 - value.count(b"=", -2)

    @api.constrains('remarks', 'justification', 'investment_conditions','external_code')
    def _check_text_length(self):
        for record in self:
            for fname in ('remarks', 'justification', 'investment_conditions','external_code'):
                value = record[fname] or ''
                if len(value) > MAX_TEXT_LENGTH:
                    label = record._fields[fname]._description_string(self.env)
                    raise ValidationError(
                        _(
                            "%(field)s cannot exceed %(max)s characters "
                            "(currently %(count)s)."
                        ) % {
                            'field': label,
                            'max': MAX_TEXT_LENGTH,
                            'count': len(value),
                        }
                    )

    @api.constrains('justification_file')
    def _check_justification_file_size(self):
        for record in self:
            size = self._binary_size(record.justification_file)
            if size > MAX_FILE_SIZE_BYTES:
                raise ValidationError(
                    _(
                        "Justification Attachment is too large (%(size).1f MB). "
                        "Maximum allowed size is %(max)s MB."
                    ) % {
                        'size': size / 1024 / 1024,
                        'max': MAX_FILE_SIZE_MB,
                    }
                )

    @api.constrains('attachment_ids')
    def _check_attachment_sizes(self):
        for record in self:
            for attachment in record.attachment_ids:
                if (attachment.file_size or 0) > MAX_FILE_SIZE_BYTES:
                    raise ValidationError(
                        _(
                            "Attachment '%(name)s' is too large (%(size).1f MB). "
                            "Maximum allowed size is %(max)s MB per file."
                        ) % {
                            'name': attachment.name,
                            'size': attachment.file_size / 1024 / 1024,
                            'max': MAX_FILE_SIZE_MB,
                        }
                    )

    @api.constrains(
        'justification_file', 'justification_file_filename', 'attachment_ids',
    )
    def _check_allowed_file_types(self):
        allowed_txt = ", ".join(sorted(ALLOWED_EXTENSIONS))

        for record in self:
            # single-file binary field
            if record.justification_file:
                filename = record.justification_file_filename or ""
                ext = os.path.splitext(filename)[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    raise ValidationError(
                        _("Justification Attachment: file type '%(ext)s' is not allowed. "
                        "Allowed types: %(allowed)s.") % {
                            'ext': ext or _("unknown"),
                            'allowed': allowed_txt,
                        }
                    )

            # multiple attachments
            for attachment in record.attachment_ids:
                ext = os.path.splitext(attachment.name or "")[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    raise ValidationError(
                        _("Attachment '%(name)s': file type '%(ext)s' is not allowed. "
                        "Allowed types: %(allowed)s.") % {
                            'name': attachment.name,
                            'ext': ext or _("unknown"),
                            'allowed': allowed_txt,
                        }
                    )

    @api.constrains('duration', 'duration_unit', 'return_frequency')
    def _check_return_frequency(self):
        for record in self:
            if not record.duration or not record.duration_unit:
                continue

            if record.duration_unit == 'days':
                duration_months = record.duration / 30.0
            elif record.duration_unit == 'months':
                duration_months = record.duration
            else:
                duration_months = record.duration * 12

            minimum_months = {
                'monthly': 1,
                'quarterly': 3,
                'half_yearly': 6,
                'annually': 12,
            }

            frequency = record.return_frequency

            if (
                frequency in minimum_months
                and duration_months < minimum_months[frequency]
            ):
                raise ValidationError(
                    _(
                        "The selected return frequency is not valid "
                        "for the investment duration of %(duration)s %(unit)s."
                    ) % {
                        'duration': record.duration,
                        'unit': record.duration_unit,
                    }
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_redemption_future(vals.get('redemption_date'))
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'investment.registration'
                ) or _('New')

        return super().create(vals_list)

    @api.constrains(
        'amount',
        'duration',
        'interest_rate',
        'investment_date',
        'investment_start_date',
        'redemption_date',
    )
    def _check_investment_values(self):
        today = fields.Date.context_today(self)
        for record in self:

            if record.amount <= 0:
                raise ValidationError(
                    _("Investment Amount must be greater than zero.")
                )

            if record.duration <= 0:
                raise ValidationError(
                    _("Duration must be greater than zero.")
                )

            if record.interest_rate <= 0:
                raise ValidationError(
                    _("Interest Rate must be greater than zero.")
                )

            if record.investment_date and record.investment_date > today:
                raise ValidationError(
                    _("The Date cannot be in the future. "
                      "Please select today's date or a past date.")
                )

            if (
                record.investment_start_date
                and record.investment_start_date > today
            ):
                raise ValidationError(
                    _("The Investment Start Date cannot be in the future. "
                      "Please select today's date or a past date.")
                )

            if (
                record.investment_date
                and record.redemption_date
                and record.redemption_date < record.investment_date
            ):
                raise ValidationError(
                    _("Redemption Date cannot be earlier than "
                      "Investment Date.")
                )

            if (
                record.investment_start_date
                and record.redemption_date
                and record.redemption_date <= record.investment_start_date
            ):
                raise ValidationError(
                    _("Redemption Date must be after the "
                      "Investment Start Date.")
                )

    @api.onchange(
        'investment_start_date',
        'duration',
        'duration_unit',
    )
    def _onchange_redemption_date(self):
        for record in self:

            if (
                record.investment_start_date
                and record.duration
                and record.duration_unit
            ):
                if record.duration_unit == 'days':
                    record.redemption_date = (
                        record.investment_start_date
                        + relativedelta(days=record.duration)
                    )
                elif record.duration_unit == 'months':
                    record.redemption_date = (
                        record.investment_start_date
                        + relativedelta(months=record.duration)
                    )
                elif record.duration_unit == 'years':
                    record.redemption_date = (
                        record.investment_start_date
                        + relativedelta(years=record.duration)
                    )

    @api.model
    def _check_redemption_future(self, value):
        if value:
            value = fields.Date.to_date(value)
            if value <= fields.Date.context_today(self):
                raise ValidationError(
                    _("The Redemption Date must be a future date. "
                      "Dates in the past or today are not allowed.")
                )

    def write(self, vals):
        if 'redemption_date' in vals:
            self._check_redemption_future(vals['redemption_date'])
            vals['redemption_reminder_sent'] = False

        tracked_fields = {
            'investment_date': 'Date',
            'psu_agency_id': 'PSU / Government Agency',
            'currency_id': 'Investment Currency',
            'amount': 'Investment Amount',
            'duration': 'Duration',
            'duration_unit': 'Duration Unit',
            'redemption_date': 'Redemption Date',
            'remarks': 'Remarks',
            'investment_type': 'Investment Type',
            'external_code': 'External Ref',
            'justification': 'Justification',
            'investment_start_date': 'Investment Start Date',
            'investment_status': 'Investment Status',
            'interest_rate': 'Interest Rate (%)',
            'interest_calculation_method': 'Interest Calculation Method',
            'return_frequency': 'Return Frequency',
            'investment_conditions': 'Investment Conditions',
        }

        history_vals = []

        for record in self:
            for field_name, field_label in tracked_fields.items():

                if field_name not in vals:
                    continue

                old_value = record[field_name]
                new_value = vals[field_name]

                if self._fields[field_name].type == 'many2one':
                    old_display = (
                        old_value.display_name
                        if old_value
                        else ''
                    )
                    new_record = self.env[
                        self._fields[field_name].comodel_name
                    ].browse(new_value) if new_value else False
                    new_display = (
                        new_record.display_name
                        if new_record
                        else ''
                    )

                elif self._fields[field_name].type == 'selection':
                    selection = dict(
                        self._fields[field_name].selection
                    )
                    old_display = selection.get(
                        old_value,
                        old_value or '',
                    )
                    new_display = selection.get(
                        new_value,
                        new_value or '',
                    )

                else:
                    old_display = old_value or ''
                    new_display = new_value or ''

                if str(old_display) != str(new_display):
                    history_vals.append({
                        'investment_id': record.id,
                        'field_name': field_label,
                        'old_value': str(old_display),
                        'new_value': str(new_display),
                        'changed_by': self.env.user.id,
                    })

        result = super().write(vals)

        if history_vals:
            self.env[
                'investment.registration.history'
            ].create(history_vals)

        return result

    def _send_redemption_reminders(self):
        Activity = self.env['mail.activity']

        activity_type = self.env.ref(
            'mail.mail_activity_data_todo',
            raise_if_not_found=False,
        )

        if not activity_type:
            return

        model_id = self.env['ir.model']._get(
            'investment.registration'
        ).id

        for investment in self:

            if investment.state != 'approved':
                continue

            if not investment.redemption_date:
                continue

            if investment.redemption_reminder_sent:
                continue

            users = self.env['res.users']

            if investment.create_uid:
                users |= investment.create_uid

            if investment.review_ids:
                reviewer_users = investment.review_ids.mapped('reviewer_id')
                users |= reviewer_users

            users = users.filtered(
                lambda user: user.active
            )

            if not users:
                continue

            message = _(
                "Investment %s is due for redemption on %s.\n\n"
                "This is a one-month advance reminder. "
                "Please review the investment and take the necessary action."
            ) % (
                investment.display_name,
                fields.Date.to_string(investment.redemption_date),
            )

            for user in users:

                existing_activity = Activity.search([
                    ('res_model', '=', 'investment.registration'),
                    ('res_id', '=', investment.id),
                    ('user_id', '=', user.id),
                    ('activity_type_id', '=', activity_type.id),
                    ('summary', '=', 'Investment Redemption Reminder'),
                ], limit=1)

                if existing_activity:
                    continue

                Activity.create({
                    'activity_type_id': activity_type.id,
                    'summary': 'Investment Redemption Reminder',
                    'note': message,
                    'res_model_id': model_id,
                    'res_id': investment.id,
                    'user_id': user.id,
                    'date_deadline': investment.redemption_date,
                })

            partner_ids = users.mapped(
                'partner_id'
            ).ids

            if partner_ids:
                investment.message_post(
                    body=message,
                    partner_ids=partner_ids,
                    message_type='notification',
                    subtype_xmlid='mail.mt_note',
                )

            investment.write({
                'redemption_reminder_sent': True,
            })

    @api.model
    def _cron_send_redemption_reminders(self):
        today = fields.Date.context_today(self)
        reminder_date = today + relativedelta(months=1)

        investments = self.search([
            ('state', '=', 'approved'),
            ('redemption_date', '=', reminder_date),
            ('redemption_reminder_sent', '=', False),
        ])

        if investments:
            investments._send_redemption_reminders()


class InvestmentRegistrationHistory(models.Model):
    _name = 'investment.registration.history'
    _description = 'Investment Registration Change History'
    _order = 'change_date desc, id desc'

    investment_id = fields.Many2one(
        'investment.registration',
        string='Investment',
        required=True,
        ondelete='cascade',
    )
    change_date = fields.Datetime(
        string='Changed On',
        required=True,
        default=fields.Datetime.now,
    )
    changed_by = fields.Many2one(
        'res.users',
        string='Changed By',
        required=True,
        default=lambda self: self.env.user,
    )
    field_name = fields.Char(
        string='Field',
        required=True,
    )
    old_value = fields.Text(
        string='Old Value',
    )
    new_value = fields.Text(
        string='New Value',
    )