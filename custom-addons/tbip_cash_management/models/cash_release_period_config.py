import calendar
from datetime import date, timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class CashReleasePeriodConfig(models.Model):
    _name = 'cash.release.period.config'
    _description = 'Cash Release Period Configuration'
    _order = 'fiscal_year_id desc, name, id'
    _inherit = ['mail.thread']

    name = fields.Char(
        string='Name',
        tracking=True,
        compute='_compute_name',
        store=True,
        readonly=False,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        readonly=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        string='Fiscal Year',
        required=True,
        tracking=True,
    )

    @api.depends('fiscal_year_id', 'target_month')
    def _compute_name(self):
        months_dict = dict(self._fields['target_month'].selection or [])
        for rec in self:
            if rec.fiscal_year_id:
                if rec.target_month and rec.target_month != 'all':
                    m_name = months_dict.get(rec.target_month, '')
                    rec.name = f"Period - {m_name} - {rec.fiscal_year_id.name}"
                else:
                    rec.name = f"Period - {rec.fiscal_year_id.name}"
            elif not rec.name:
                rec.name = _('Release Calendar')

    @api.onchange('fiscal_year_id', 'target_month')
    def _onchange_fiscal_year_id(self):
        months_dict = dict(self._fields['target_month'].selection or [])
        if self.fiscal_year_id:
            if self.target_month and self.target_month != 'all':
                m_name = months_dict.get(self.target_month, '')
                self.name = f"Period - {m_name} - {self.fiscal_year_id.name}"
            else:
                self.name = f"Period - {self.fiscal_year_id.name}"

    frequency = fields.Selection([
        ('weekly', 'Weekly'),
        ('biweekly', 'Bi-weekly'),
        ('monthly', 'Monthly'),
        ('custom', 'Custom'),
    ], string='Frequency', default='weekly', required=True, tracking=True)
    
    align_to_weekday = fields.Boolean(
        string="Align to Weekday",
        default=False,
        tracking=True,
        help="If checked, Weekly and Bi-weekly periods will automatically align to the chosen Start of Week."
    )
    start_of_week = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday'),
    ], string="Start of Week", default='0', tracking=True)
    partial_week_handling = fields.Selection([
        ('separate', 'Keep as separate period'),
        ('merge', 'Merge short partial weeks'),
    ], string="Partial Week Handling", default='merge', required=True, tracking=True,
       help="A short first or last period (with fewer working days than the threshold) "
            "will be merged with the adjacent period within the same month.")
    min_working_days = fields.Integer(
        string="Minimum Working Days per Period",
        default=3,
        tracking=True,
        help="1-5 for weekly, 1-10 for bi-weekly.",
    )

    exclude_weekends = fields.Boolean(
        string="Exclude Weekends",
        default=False,
        tracking=True,
        help="If checked, the generated periods will automatically exclude the selected weekend days."
    )
    exclude_mon = fields.Boolean(string="Mon", tracking=True)
    exclude_tue = fields.Boolean(string="Tue", tracking=True)
    exclude_wed = fields.Boolean(string="Wed", tracking=True)
    exclude_thu = fields.Boolean(string="Thu", tracking=True)
    exclude_fri = fields.Boolean(string="Fri", tracking=True)
    exclude_sat = fields.Boolean(string="Sat", default=True, tracking=True)
    exclude_sun = fields.Boolean(string="Sun", default=True, tracking=True)

    target_month = fields.Selection([
        ('all', 'All Months'),
        ('1', 'January'), ('2', 'February'), ('3', 'March'),
        ('4', 'April'), ('5', 'May'), ('6', 'June'),
        ('7', 'July'), ('8', 'August'), ('9', 'September'),
        ('10', 'October'), ('11', 'November'), ('12', 'December'),
    ], string='Target Month', default='all', required=True, tracking=True,
       help="Select 'All Months' to generate for the entire fiscal year, or choose a specific month.")
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('inactive', 'Deactivated'),
    ], string='Status', default='draft', required=True, tracking=True)
    active = fields.Boolean(default=True)
    line_ids = fields.One2many(
        'cash.release.period.config.line',
        'config_id',
        string='Period Lines',
        copy=True,
    )
    notes = fields.Text(string='Notes')

    @api.constrains('fiscal_year_id', 'target_month', 'state', 'company_id')
    def _check_unique_active_config(self):
        for rec in self:
            if rec.state == 'active':
                domain = [
                    ('company_id', '=', rec.company_id.id),
                    ('fiscal_year_id', '=', rec.fiscal_year_id.id),
                    ('state', '=', 'active'),
                    ('id', '!=', rec.id),
                ]
                if rec.target_month != 'all':
                    domain.append(('target_month', 'in', [rec.target_month, 'all']))
                existing = self.search(domain, limit=1)
                if existing:
                    raise ValidationError(_(
                        "An active period configuration already exists for Fiscal Year (%s) with matching month coverage."
                    ) % (rec.fiscal_year_id.name))

    @api.constrains('partial_week_handling', 'min_working_days', 'frequency')
    def _check_min_working_days(self):
        for rec in self:
            if rec.partial_week_handling != 'merge' or rec.frequency not in ('weekly', 'biweekly'):
                continue
            max_days = 5 if rec.frequency == 'weekly' else 10
            if not 1 <= rec.min_working_days <= max_days:
                raise ValidationError(_(
                    "Minimum Working Days per Period must be between 1 and %s for %s periods."
                ) % (max_days, dict(self._fields['frequency'].selection)[rec.frequency]))

    def _get_excluded_weekdays(self):
        self.ensure_one()
        if not self.exclude_weekends:
            return set()
        flags = [self.exclude_mon, self.exclude_tue, self.exclude_wed, self.exclude_thu,
                 self.exclude_fri, self.exclude_sat, self.exclude_sun]
        return {day for day, excluded in enumerate(flags) if excluded}

    def _count_working_days(self, d_from, d_to):
        self.ensure_one()
        if not d_from or not d_to or d_from > d_to:
            return 0
        excluded = self._get_excluded_weekdays()
        return sum(
            1 for i in range((d_to - d_from).days + 1)
            if (d_from + timedelta(days=i)).weekday() not in excluded
        )

    def _merge_short_periods(self, periods):
        """Merge a short first/last period of a month into its neighbour.

        :param periods: list of (date_from, date_to) of one month, in date order
        :return: list of (date_from, date_to, merged)
        """
        self.ensure_one()
        result = [(start, end, False) for start, end in periods]
        threshold = self.min_working_days
        if len(result) >= 2 and self._count_working_days(result[0][0], result[0][1]) < threshold:
            result[1] = (result[0][0], result[1][1], True)
            result.pop(0)
        if len(result) >= 2 and self._count_working_days(result[-1][0], result[-1][1]) < threshold:
            result[-2] = (result[-2][0], result[-1][1], True)
            result.pop()
        return result

    def action_activate(self):
        for rec in self:
            if not rec.line_ids:
                raise UserError(_("Cannot activate configuration without any period lines."))
            rec._validate_line_dates()
            rec.state = 'active'

    def action_deactivate(self):
        for rec in self:
            rec.state = 'inactive'

    def _get_linked_cash_releases(self, states=None):
        """Find cash releases (T1 and T2) linked to period lines of this configuration.
        
        :param states: list of states to filter by (e.g. ['approved'])
        :return: list of formatted string descriptions of linked releases
        """
        self.ensure_one()
        if not self.line_ids:
            return []
        line_ids = self.line_ids.ids
        domain_t1 = [('period_config_line_id', 'in', line_ids)]
        domain_t2 = [('period_config_line_id', 'in', line_ids)]
        if states:
            domain_t1.append(('state', 'in', states))
            domain_t2.append(('state', 'in', states))

        t1_releases = self.env['cash.release.t1'].search(domain_t1)
        t2_releases = self.env['cash.release.t2'].search(domain_t2)

        descriptions = []
        for r in t1_releases:
            p_name = r.period_config_line_id.display_name or r.period_config_line_id.name
            st = dict(r._fields['state'].selection).get(r.state, r.state)
            descriptions.append(f"T1 Release: {r.name or 'Draft'} (Period: {p_name}, Status: {st})")
        for r in t2_releases:
            p_name = r.period_config_line_id.display_name or r.period_config_line_id.name
            st = dict(r._fields['state'].selection).get(r.state, r.state)
            descriptions.append(f"T2 Release: {r.name or 'Draft'} (Period: {p_name}, Status: {st})")

        return descriptions

    def action_set_to_draft(self):
        for rec in self:
            approved_releases = rec._get_linked_cash_releases(states=['approved'])
            if approved_releases:
                raise UserError(_(
                    "Cannot reset '%s' to Draft because approved Cash Release(s) already exist for its active periods:\n\n%s\n\n"
                    "Resetting an active period configuration with approved releases is not allowed, as regenerating or modifying periods would invalidate active cash limits."
                ) % (rec.name or rec.display_name, '\n'.join(f"• {item}" for item in approved_releases)))
            rec.state = 'draft'

    def unlink(self):
        for rec in self:
            rec.line_ids._check_linked_cash_releases()
        return super().unlink()

    def _validate_line_dates(self):
        for rec in self:
            lines = rec.line_ids.sorted(key=lambda l: (l.date_from, l.date_to))
            for i in range(len(lines)):
                l1 = lines[i]
                if l1.date_from > l1.date_to:
                    raise ValidationError(_(
                        "Period '%s' in %s has Start Date (%s) after End Date (%s)."
                    ) % (l1.name, l1.month_display, l1.date_from.strftime('%d/%m/%Y'), l1.date_to.strftime('%d/%m/%Y')))
                for j in range(i + 1, len(lines)):
                    l2 = lines[j]
                    if l1.month_selection == l2.month_selection and l1.name == l2.name:
                        raise ValidationError(_(
                            "Duplicate period name '%s' in month %s."
                        ) % (l1.name, l1.month_display))
                    if max(l1.date_from, l2.date_from) <= min(l1.date_to, l2.date_to):
                        raise ValidationError(_(
                            "Overlapping dates between period '%s' (%s to %s) and period '%s' (%s to %s)."
                        ) % (
                            l1.name, l1.date_from.strftime('%d/%m/%Y'), l1.date_to.strftime('%d/%m/%Y'),
                            l2.name, l2.date_from.strftime('%d/%m/%Y'), l2.date_to.strftime('%d/%m/%Y'),
                        ))

    def action_generate_periods(self):
        """Auto-generate period lines (weekly, bi-weekly, or monthly) across all months or a target month for the selected Fiscal Year."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Periods can only be generated when configuration is in Draft state."))

            if not rec.fiscal_year_id or not rec.fiscal_year_id.date_from or not rec.fiscal_year_id.date_to:
                raise UserError(_("Please select a valid Fiscal Year with Start and End Dates."))

            if rec.frequency == 'custom':
                raise UserError(_("Period generation is not available for Custom frequency. Please add period lines manually."))

            fy_start = rec.fiscal_year_id.date_from
            fy_end = rec.fiscal_year_id.date_to
            target_m = rec.target_month or 'all'

            # Unlink all existing lines so every generation cleanly replaces the lines for the chosen target scope
            rec.line_ids.unlink()
            rec.invalidate_recordset(['line_ids'])
            seq = 10

            lines_to_create = []

            months_to_process = []
            if target_m == 'all':
                cur_date = fy_start
                while cur_date <= fy_end:
                    m = cur_date.month
                    if m not in [x[0] for x in months_to_process]:
                        y = cur_date.year
                        months_to_process.append((m, y))
                    if m == 12:
                        cur_date = date(cur_date.year + 1, 1, 1)
                    else:
                        cur_date = date(cur_date.year, m + 1, 1)
            else:
                m_int = int(target_m)
                target_year = fy_start.year
                if m_int < fy_start.month:
                    target_year = fy_end.year
                months_to_process = [(m_int, target_year)]

            for cal_month, target_year in months_to_process:
                m_start = max(date(target_year, cal_month, 1), fy_start)
                last_day = calendar.monthrange(target_year, cal_month)[1]
                m_end = min(date(target_year, cal_month, last_day), fy_end)

                if rec.frequency == 'monthly':
                    lines_to_create.append({
                        'config_id': rec.id,
                        'sequence': seq,
                        'month_selection': str(cal_month),
                        'name': 'P1',
                        'date_from': m_start,
                        'date_to': m_end,
                        'state': 'active',
                    })
                    seq += 10
                elif rec.frequency in ('weekly', 'biweekly'):
                    step_days = 7 if rec.frequency == 'weekly' else 14
                    weekend_days_list = rec._get_excluded_weekdays()
                    current_start = m_start
                    month_periods = []
                    while current_start <= m_end:
                        if rec.align_to_weekday and rec.start_of_week:
                            s_weekday = int(rec.start_of_week)
                            c_weekday = current_start.weekday()
                            days_to_next = (s_weekday - c_weekday) % 7
                            if days_to_next == 0:
                                current_end = current_start + timedelta(days=step_days - 1)
                            else:
                                current_end = current_start + timedelta(days=days_to_next - 1)
                        else:
                            current_end = current_start + timedelta(days=step_days - 1)
                            
                        if current_end > m_end:
                            current_end = m_end

                        original_current_end = current_end
                        if weekend_days_list:
                            while current_start <= current_end and current_start.weekday() in weekend_days_list:
                                current_start += timedelta(days=1)
                                
                            while current_end >= current_start and current_end.weekday() in weekend_days_list:
                                current_end -= timedelta(days=1)
                                
                            if current_start > current_end or current_start > m_end:
                                current_start = original_current_end + timedelta(days=1)
                                continue

                        month_periods.append((current_start, current_end))
                        current_start = original_current_end + timedelta(days=1)

                    if rec.partial_week_handling == 'merge':
                        month_periods = rec._merge_short_periods(month_periods)
                    else:
                        month_periods = [(start, end, False) for start, end in month_periods]

                    for p_num, (p_start, p_end, merged) in enumerate(month_periods, start=1):
                        lines_to_create.append({
                            'config_id': rec.id,
                            'sequence': seq,
                            'month_selection': str(cal_month),
                            'name': f"P{p_num}",
                            'date_from': p_start,
                            'date_to': p_end,
                            'is_merged': merged,
                            'state': 'active',
                        })
                        seq += 10

            if lines_to_create:
                self.env['cash.release.period.config.line'].create(lines_to_create)
                rec.invalidate_recordset(['line_ids'])

            all_lines = rec.line_ids.sorted(key=lambda l: (l.date_from, l.date_to, l.id))
            seq_val = 10
            for line in all_lines:
                line.sequence = seq_val
                seq_val += 10
            rec.invalidate_recordset(['line_ids'])

        return True


class CashReleasePeriodConfigLine(models.Model):
    _name = 'cash.release.period.config.line'
    _description = 'Cash Release Period Configuration Line'
    _order = 'date_from, sequence, id'

    config_id = fields.Many2one(
        'cash.release.period.config',
        string='Configuration',
        ondelete='cascade',
        required=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='config_id.company_id',
        store=True,
        readonly=True,
    )
    fiscal_year_id = fields.Many2one(
        'account.fiscal.year',
        related='config_id.fiscal_year_id',
        store=True,
        readonly=True,
    )
    sequence = fields.Integer(string='Sequence', default=10)
    month_selection = fields.Selection([
        ('1', 'January'), ('2', 'February'), ('3', 'March'),
        ('4', 'April'), ('5', 'May'), ('6', 'June'),
        ('7', 'July'), ('8', 'August'), ('9', 'September'),
        ('10', 'October'), ('11', 'November'), ('12', 'December'),
    ], string='Month', required=True)
    month_display = fields.Char(string='Month Name', compute='_compute_month_display', store=True)
    name = fields.Char(string='Period', required=True, help='Period name, e.g. P1, P2, P3')
    date_from = fields.Date(string='Start Date', required=True)
    date_to = fields.Date(string='End Date', required=True)
    working_days = fields.Integer(
        string='Working Days',
        compute='_compute_working_days',
        store=True,
    )
    is_merged = fields.Boolean(
        string='Merged Period',
        readonly=True,
        help='Set when a short partial week was merged into this period.',
    )
    state = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
    ], string='Status', default='active', required=True)

    @api.depends(
        'date_from', 'date_to', 'config_id.exclude_weekends',
        'config_id.exclude_mon', 'config_id.exclude_tue', 'config_id.exclude_wed',
        'config_id.exclude_thu', 'config_id.exclude_fri', 'config_id.exclude_sat',
        'config_id.exclude_sun',
    )
    def _compute_working_days(self):
        for rec in self:
            rec.working_days = rec.config_id._count_working_days(rec.date_from, rec.date_to) if rec.config_id else 0

    @api.depends('month_selection', 'name')
    def _compute_month_display(self):
        months_dict = dict(self._fields['month_selection'].selection or [])
        for rec in self:
            rec.month_display = months_dict.get(rec.month_selection, '')

    @api.depends('month_display', 'name', 'date_from', 'date_to')
    def _compute_display_name(self):
        for rec in self:
            date_str = ""
            if rec.date_from and rec.date_to:
                date_str = f" ({rec.date_from.strftime('%d/%m/%Y')} - {rec.date_to.strftime('%d/%m/%Y')})"
            month_part = rec.month_display or ''
            name_part = rec.name or ''
            if month_part and name_part:
                period_str = f"{month_part} - {name_part}"
            else:
                period_str = month_part or name_part
            rec.display_name = f"{period_str}{date_str}".strip()

    def name_get(self):
        res = []
        for rec in self:
            date_str = ""
            if rec.date_from and rec.date_to:
                date_str = f" ({rec.date_from.strftime('%d/%m/%Y')} - {rec.date_to.strftime('%d/%m/%Y')})"
            month_part = rec.month_display or ''
            name_part = rec.name or ''
            if month_part and name_part:
                period_str = f"{month_part} - {name_part}"
            else:
                period_str = month_part or name_part
            display = f"{period_str}{date_str}".strip()
            res.append((rec.id, display))
        return res

    def _check_linked_cash_releases(self):
        """Check if any line in self is linked to any Cash Release (T1 or T2).
        If linked, raise an end-user friendly UserError detailing the release name,
        type, period, and status.
        """
        if not self:
            return
        line_ids = self.ids
        t1_releases = self.env['cash.release.t1'].search([('period_config_line_id', 'in', line_ids)])
        t2_releases = self.env['cash.release.t2'].search([('period_config_line_id', 'in', line_ids)])

        if not t1_releases and not t2_releases:
            return

        lines_detail = []
        state_dict_t1 = dict(self.env['cash.release.t1']._fields['state'].selection)
        state_dict_t2 = dict(self.env['cash.release.t2']._fields['state'].selection)

        for r in t1_releases:
            period_str = r.period_config_line_id.display_name or r.period_config_line_id.name
            st = state_dict_t1.get(r.state, r.state)
            org = r.segment1.display_name if r.segment1 else ''
            org_info = f" - Organisation: {org}" if org else ""
            lines_detail.append(
                f"• Tier 1 Cash Release: '{r.name or 'Draft'}' (Status: {st}{org_info}) → Linked Period: {period_str}"
            )

        for r in t2_releases:
            period_str = r.period_config_line_id.display_name or r.period_config_line_id.name
            st = state_dict_t2.get(r.state, r.state)
            org = r.segment1.display_name if r.segment1 else ''
            org_info = f" - Organisation: {org}" if org else ""
            lines_detail.append(
                f"• Tier 2 Sub Allocation: '{r.name or 'Draft'}' (Status: {st}{org_info}) → Linked Period: {period_str}"
            )

        msg = _(
            "Cannot delete or regenerate period lines because the following Cash Release(s) are currently referencing them:\n\n"
            "%(details)s\n\n"
            "Action Required:\n"
            "Period lines cannot be deleted or re-generated while Cash Releases are linked to them. "
            "Please cancel, reassign, or delete the linked Cash Release(s) before deleting or regenerating these periods."
        ) % {'details': '\n'.join(lines_detail)}

        raise UserError(msg)

    def unlink(self):
        self._check_linked_cash_releases()
        return super().unlink()



