from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
import json
from lxml import etree


class BudgetLines(models.Model):
    _name = "budget.lines"
    _description = "Budget Lines"

    name = fields.Char(compute='_compute_line_name')
    # crossovered_budget_id = fields.Many2one('crossovered.budget', 'Budget', ondelete='cascade', index=True)
    analytic_account_id = fields.Many2one('account.analytic.account', 'Analytic Account')
    # analytic_plan_id = fields.Many2one('account.analytic.group', 'Analytic Plan', related='analytic_account_id.plan_id', readonly=True)
    # general_budget_id = fields.Many2one('account.budget.post', 'Budgetary Position')
    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', required=True)
    paid_date = fields.Date('Paid Date')
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    planned_amount = fields.Monetary(
        'Planned Amount', required=True,
        help="Amount you plan to earn/spend. Record a positive amount if it is a revenue and a negative amount if it is a cost.")
    practical_amount = fields.Monetary(
        compute='_compute_practical_amount', string='Practical Amount', help="Amount really earned/spent.")
    theoritical_amount = fields.Monetary(
        compute='_compute_theoritical_amount', string='Theoretical Amount',
        help="Amount you are supposed to have earned/spent at this date.")
    percentage = fields.Float(
        compute='_compute_percentage', string='Achievement',
        help="Comparison between practical and theoretical amount. This measure tells you if you are below or over budget.")
    company_id = fields.Many2one(related='budget_id.company_id', comodel_name='res.company',
        string='Company', store=True, readonly=True)
    is_above_budget = fields.Boolean(compute='_is_above_budget')
    crossovered_budget_state = fields.Selection(related='budget_id.state', string='Budget State', store=True, readonly=True)
    
    
    budget_distribution_id=fields.Many2one("budget.distribution",string="Budget Distribution")
    # general_budget_id = fields.Many2one(
    #     'account.budget.post', 
    #     'Budgetary Position',
    #     domain=lambda self: [('company_id', '=', self.env.company.id)]
    # )
    distribution_line_id=fields.Char("Distribution Line")
    commitment=fields.Char("Obligations")
    encumbrance=fields.Char("Commitment")
    commit=fields.Monetary(string="Obligations Amount",compute="_compute_commitment_amount")
    encum=fields.Monetary(string="Commitment Amount", compute="_compute_encum_amount")
    balance=fields.Monetary(
        string="Balance",
        currency_field="currency_id", compute="_compute_balance",
        
    )
    segment1 = fields.Many2one('account.analytic.account', string="Segment 1")
    segment2 = fields.Many2one('account.analytic.account', string="Segment 2")
    segment3 = fields.Many2one('account.analytic.account', string="Segment 3")
    segment4 = fields.Many2one('account.analytic.account', string="Segment 4")
    segment5 = fields.Many2one('account.analytic.account', string="Segment 5")
    segment6 = fields.Many2one('account.analytic.account', string="Segment 6")
    segment7 = fields.Many2one('account.analytic.account', string="Segment 7")
    segment8 = fields.Many2one('account.analytic.account', string="Segment 8")
    segment9 = fields.Many2one('account.analytic.account', string="Segment 9")
    segment10 = fields.Many2one('account.analytic.account', string="Segment 10")

    approved_amount = fields.Monetary(
        string="Approved",
        currency_field="currency_id",
        
    )
    revised_amount = fields.Monetary(
        string="Revised",
        currency_field="currency_id",
        
    )
    allocated_vs_budget_amount = fields.Monetary(
        string="Allocated vs Budget",
        currency_field="currency_id",
        
    )
    account_id = fields.Many2one(
        "account.account",
        string="Account",context={'show_parent_account': True}
    )

    account_domain = fields.Char(
        string="Account Domain",
        compute="_compute_account_domain",
        store=False
    )
    group_id = fields.Many2one(
        "account.group",
        string="Account Group",
        store=True
    )
    # allocation_ids = fields.One2many(
    #     'crossovered.budget.lines.allocation',
    #     'budget_line_id',
    #     string="Allocations"
    # )
    
    budget_id=fields.Many2one('budget.budget',string="Budget",ondelete='cascade', index=True)
    account_chapter_id=fields.Many2one('account.chapter',string="Group")
    account_sub_chapter_id=fields.Many2one('account.chapter',string="Sub Group")
    account_chapter_domain = fields.Char(compute='_compute_account_chapter_domain',store=False)
    
    budget_distribution_id = fields.Many2one(
    "budget.distribution",
    string="Budget Distribution",
    ondelete='cascade',
    index=True)

    
    @api.depends('account_chapter_id')
    def _compute_account_chapter_domain(self):
        for rec in self:
            if rec.account_chapter_id:
                domain = [('parent_id', '=', rec.account_chapter_id.id)]
            else:
                domain = [('id', '=', False)] 
            rec.account_chapter_domain = json.dumps(domain)

    

    def _is_above_budget(self):
        for line in self:
            if line.theoritical_amount >= 0:
                line.is_above_budget = line.practical_amount > line.theoritical_amount
            else:
                line.is_above_budget = line.practical_amount < line.theoritical_amount

    def _compute_line_name(self):
        #just in case someone opens the budget line in form view
        for line in self:
            computed_name = line.budget_id.name
            # if line.general_budget_id:
            #     computed_name += ' - ' + line.general_budget_id.name
            if line.analytic_account_id:
                computed_name += ' - ' + line.analytic_account_id.name
            line.name = computed_name

    

    def _compute_theoritical_amount(self):
        # beware: 'today' variable is mocked in the python tests and thus, its implementation matter
        today = fields.Date.today()
        for line in self:
            if line.paid_date:
                if today <= line.paid_date:
                    theo_amt = 0.00
                else:
                    theo_amt = line.planned_amount
            else:
                line_timedelta = line.date_to - line.date_from
                elapsed_timedelta = today - line.date_from

                if elapsed_timedelta.days < 0:
                    # If the budget line has not started yet, theoretical amount should be zero
                    theo_amt = 0.00
                elif line_timedelta.days > 0 and today < line.date_to:
                    # If today is between the budget line date_from and date_to
                    theo_amt = (elapsed_timedelta.total_seconds() / line_timedelta.total_seconds()) * line.planned_amount
                else:
                    theo_amt = line.planned_amount
            line.theoritical_amount = theo_amt

    def _compute_percentage(self):
        for line in self:
            if line.theoritical_amount != 0.00:
                line.percentage = float((line.practical_amount or 0.0) / line.theoritical_amount)
            else:
                line.percentage = 0.00

    # @api.constrains('general_budget_id', 'analytic_account_id')
    # def _must_have_analytical_or_budgetary_or_both(self):
    #     if not self.analytic_account_id and not self.general_budget_id:
    #         pass
            # raise ValidationError(
            #     _("You have to enter at least a budgetary position or analytic account on a budget line."))

    
   

    @api.constrains('date_from', 'date_to')
    def _line_dates_between_budget_dates(self):
        for rec in self:
            budget_date_from = rec.budget_id.date_from
            budget_date_to = rec.budget_id.date_to
            if rec.date_from:
                date_from = rec.date_from
                if date_from < budget_date_from or date_from > budget_date_to:
                    raise ValidationError(_('"Start Date" of the budget line should be included in the Period of the budget'))
            if rec.date_to:
                date_to = rec.date_to
                if date_to < budget_date_from or date_to > budget_date_to:
                    raise ValidationError(_('"End Date" of the budget line should be included in the Period of the budget'))
                
                
    
    # @api.depends("general_budget_id.account_ids")
    # def _compute_account_domain(self):
    #     for line in self:
    #         accounts = line.general_budget_id.mapped("account_ids")
    #         domain = [('id', 'in', accounts.ids)] if accounts else []
    #         line.account_domain = str(domain)
    
    @api.depends('account_sub_chapter_id', 'account_chapter_id')
    def _compute_account_domain(self):
        """Compute domain dynamically without using child_of()."""
        def get_all_child_chapters(chapter):
            all_children = chapter.child_ids
            for child in chapter.child_ids:
                all_children |= get_all_child_chapters(child)
            return all_children

        for rec in self:
            allowed_accounts = []

            
            if rec.account_sub_chapter_id:
                allowed_accounts = rec.account_sub_chapter_id.account_ids.ids

            # Else if main Chapter selected , include its and all child chapters' accounts
            elif rec.account_chapter_id:
                all_chapters = rec.account_chapter_id | get_all_child_chapters(rec.account_chapter_id)
                allowed_accounts = self.env['account.chapter'].browse(all_chapters.ids).mapped('account_ids').ids

            rec.account_domain = str([('id', 'in', allowed_accounts)])

    @api.onchange("account_id")
    def _onchange_account_id(self):
        for line in self:
            if line.account_id:
                line.group_id = line.account_id.group_id
            else:
                line.group_id = False


    @api.model
    def default_get(self, fields_list):
        """Set default segment values from current user for budget lines."""
        res = super().default_get(fields_list)
        user = self.env.user

        for i in range(1, 11):
            segment_field = f'segment{i}'
            user_default = getattr(user, f'segment{i}_id', False)
            if segment_field in fields_list and user_default:
                res[segment_field] = user_default.id
        return res


    def _encum_segment_domain(self):
        # Match each segment to its plan column (segmentN -> plan -> _column_name)
        self.ensure_one()
        Plan = self.env['account.analytic.plan']
        domain = []
        for i in range(1, 11):
            plan = Plan.search([('segments', '=', 'segment%d' % i)], limit=1)
            if not plan:
                continue
            column = plan._column_name()
            seg = getattr(self, 'segment%d' % i, False)
            domain.append((column, '=', seg.id if seg else False))
        return domain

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
                node.set("invisible", "1")
                try:
                    modifiers = json.loads(node.get('modifiers') or '{}')
                except Exception:
                    modifiers = {}
                modifiers['invisible'] = True
                node.set('modifiers', json.dumps(modifiers))
                continue

            node.set("string", plan.name or field_name.capitalize())
            allowed_field = f'allowed_{field_name}_ids'
            allowed_values = getattr(user, allowed_field, self.env['account.analytic.account'])
            allowed_ids = allowed_values.ids

            if allowed_ids:
                node.set("domain", f"[('id','child_of',{allowed_ids}),('block_entries','=',False)]")
            else:
                node.set("domain", f"[('plan_id','=',{plan.id}),('block_entries','=',False)]")
        form_meta['arch'] = etree.tostring(arch, encoding='unicode')

        return res
    
    
    def action_open_budget_entries(self):
        AnalyticLine = self.env['account.analytic.line']
        action = self.env['ir.actions.act_window']._for_xml_id(
            'analytic.account_analytic_line_action_entries'
        )

        domain = [
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('is_commitment', '=', False),
            ('is_encumbrance', '=', False),
            ('general_account_id.system_defined', '=', False),
        ]

        for i in range(1, 11):
            seg_field = f'segment{i}'
            seg_val = getattr(self, seg_field, False)
            if seg_val:
                domain.append((f'move_line_id.move_id.{seg_field}', '=', seg_val.id))
            else:
                domain.append((f'move_line_id.move_id.{seg_field}', '=', False))

        IrConfig = self.env['ir.config_parameter'].sudo()
        enable_budget_control = IrConfig.get_param('tbip_base.enable_budget_control') in ['1', True, 'True']
        # control_level = IrConfig.get_param('tbip_base.control_level')
        control_level = self.env.company.control_level
        print("------------------------------------control_level",control_level)

        if enable_budget_control:
            if control_level == 'group' and self.account_chapter_id:
                domain.append(('account_chapter_id', '=', self.account_chapter_id.id))
            elif control_level == 'sub_group' and self.account_sub_chapter_id:
                domain.append(('account_sub_chapter_id', '=', self.account_sub_chapter_id.id))
            elif control_level == 'account' and self.account_id:
                domain.append(('general_account_id', '=', self.account_id.id))
        else:
            if self.account_chapter_id:
                domain.append(('account_chapter_id', '=', self.account_chapter_id.id))

        action['domain'] = domain
        return action

    

    def action_open_commit_entries(self):
        AnalyticLine = self.env['account.analytic.line']
        action = self.env['ir.actions.act_window']._for_xml_id(
            'analytic.account_analytic_line_action_entries'
        )

        domain = [
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('is_commitment', '=', True),
            ('general_account_id.system_defined', '=', False),
        ]

        for i in range(1, 11):
            seg_field = f'segment{i}'
            seg_val = getattr(self, seg_field, False)
            if seg_val:
                domain.append((f'move_line_id.move_id.{seg_field}', '=', seg_val.id))
            else:
                domain.append((f'move_line_id.move_id.{seg_field}', '=', False))

                

        IrConfig = self.env['ir.config_parameter'].sudo()
        enable_budget_control = IrConfig.get_param('tbip_base.enable_budget_control') in ['1', True, 'True']
        # control_level = IrConfig.get_param('tbip_base.control_level')
        control_level = self.env.company.control_level

        if enable_budget_control:
            if control_level == 'group' and self.account_chapter_id:
                domain.append(('account_chapter_id', '=', self.account_chapter_id.id))
            elif control_level == 'sub_group' and self.account_sub_chapter_id:
                domain.append(('account_sub_chapter_id', '=', self.account_sub_chapter_id.id))
            elif control_level == 'account' and self.account_id:
                domain.append(('general_account_id', '=', self.account_id.id))
        else:
            if self.account_chapter_id:
                domain.append(('account_chapter_id', '=', self.account_chapter_id.id))

        action['domain'] = domain
        return action

    def action_open_encum_entries(self):
        action = self.env['ir.actions.act_window']._for_xml_id(
            'analytic.account_analytic_line_action_entries'
        )

        domain = [
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('is_encumbrance', '=', True),
            ('general_account_id.system_defined', '=', False),
        ]

        # Same segment match as the encum amount so entries agree with it
        domain += self._encum_segment_domain()

        IrConfig = self.env['ir.config_parameter'].sudo()
        enable_budget_control = IrConfig.get_param('tbip_base.enable_budget_control') in ['1', True, 'True']
        # control_level = IrConfig.get_param('tbip_base.control_level')
        control_level = self.env.company.control_level

        if enable_budget_control:
            if control_level == 'group' and self.account_chapter_id:
                domain.append(('account_chapter_id', '=', self.account_chapter_id.id))
            elif control_level == 'sub_group' and self.account_sub_chapter_id:
                domain.append(('account_sub_chapter_id', '=', self.account_sub_chapter_id.id))
            elif control_level == 'account' and self.account_id:
                domain.append(('general_account_id', '=', self.account_id.id))
        else:
            if self.account_chapter_id:
                domain.append(('account_chapter_id', '=', self.account_chapter_id.id))
        action['domain'] = domain
        return action

 
    
    
    @api.depends(
        'account_id', 'date_from', 'date_to',
        'segment1', 'segment2', 'segment3', 'segment4',
        'segment5', 'segment6', 'segment7',
        'account_chapter_id', 'account_sub_chapter_id'
    )
    def _compute_practical_amount(self):
        AnalyticLine = self.env['account.analytic.line']
        IrConfig = self.env['ir.config_parameter'].sudo()

        enable_budget_control = IrConfig.get_param('tbip_base.enable_budget_control') in ['1', True, 'True']
        # control_level = IrConfig.get_param('tbip_base.control_level')
        control_level = self.env.company.control_level

        for line in self:
            domain = [
                ('is_commitment', '=', False),
                ('is_encumbrance', '=', False),
                ('general_account_id.system_defined', '=', False)
            ]

            if enable_budget_control:
                if control_level == 'group' and not line.account_chapter_id:
                    line.practical_amount = 0.0
                    continue
                elif control_level == 'sub_group' and not line.account_sub_chapter_id:
                    line.practical_amount = 0.0
                    continue
                elif control_level == 'account' and not line.account_id:
                    line.practical_amount = 0.0
                    continue

            if line.date_from:
                domain.append(('date', '>=', line.date_from))
            if line.date_to:
                domain.append(('date', '<=', line.date_to))

            # for i in range(1, 11):
            #     seg_field = f'segment{i}'
            #     seg_val = getattr(line, seg_field, False)
            #     if seg_val:
            #         domain.append((f'move_line_id.move_id.{seg_field}', '=', seg_val.id))
            #     else:
            #         domain.append((f'move_line_id.move_id.{seg_field}', '=', False))

            if enable_budget_control:
                if control_level == 'group' and line.account_chapter_id:
                    domain.append(('account_chapter_id', '=', line.account_chapter_id.id))
                elif control_level == 'sub_group' and line.account_sub_chapter_id:
                    domain.append(('account_sub_chapter_id', '=', line.account_sub_chapter_id.id))
                elif control_level == 'account' and line.account_id:
                    domain.append(('general_account_id', '=', line.account_id.id))
            else:
                if not line.account_chapter_id:
                    line.practical_amount = 0.0
                    continue
                domain.append(('account_chapter_id', '=', line.account_chapter_id.id))

            analytic_lines = AnalyticLine.search(domain)

            # Budget line segments
            budget_segment_ids = {
                getattr(line, f"segment{i}").id
                for i in range(1, 11)
                if getattr(line, f"segment{i}", False)
            }

            # Match analytic distribution on the move line
            analytic_lines = analytic_lines.filtered(
                lambda al: {
                    int(a.strip())
                    for key, percentage in (al.move_line_id.analytic_distribution or {}).items()
                    if percentage
                    for a in str(key).split(',')
                    if a.strip()
                } == budget_segment_ids
            )

            line.practical_amount = abs(sum(analytic_lines.mapped('amount')))
    
    @api.depends(
        'account_id', 'date_from', 'date_to',
        'segment1', 'segment2', 'segment3', 'segment4',
        'segment5', 'segment6', 'segment7',
        'account_chapter_id', 'account_sub_chapter_id'
    )
    def _compute_encum_amount(self):
        AnalyticLine = self.env['account.analytic.line']
        IrConfig = self.env['ir.config_parameter'].sudo()

        enable_budget_control = IrConfig.get_param('tbip_base.enable_budget_control') in ['1', True, 'True']
        # control_level = IrConfig.get_param('tbip_base.control_level')
        control_level = self.env.company.control_level
    
        for line in self:
            domain = [
                ('is_encumbrance', '=', True),
                ('general_account_id.system_defined', '=', False),
            ]

            if enable_budget_control:
                if control_level == 'group' and not line.account_chapter_id:
                    line.encum = 0.0
                    continue
                elif control_level == 'sub_group' and not line.account_sub_chapter_id:
                    line.encum = 0.0
                    continue
                elif control_level == 'account' and not line.account_id:
                    line.encum = 0.0
                    continue

            if line.date_from:
                domain.append(('date', '>=', line.date_from))
            if line.date_to:
                domain.append(('date', '<=', line.date_to))

            # Config-driven segment match: only this line's own segments
            domain += line._encum_segment_domain()

            if enable_budget_control:
                if control_level == 'group' and line.account_chapter_id:
                    domain.append(('account_chapter_id', '=', line.account_chapter_id.id))
                elif control_level == 'sub_group' and line.account_sub_chapter_id:
                    domain.append(('account_sub_chapter_id', '=', line.account_sub_chapter_id.id))
                elif control_level == 'account' and line.account_id:
                    domain.append(('general_account_id', '=', line.account_id.id))
            else:
                if not line.account_chapter_id:
                    line.encum = 0.0
                    continue
                domain.append(('account_chapter_id', '=', line.account_chapter_id.id))
            result = AnalyticLine.read_group(domain, ['amount:sum'], [])
            line.encum = abs(result[0].get('amount', 0.0)) if result else 0.0

    
    @api.depends(
    'account_id', 'date_from', 'date_to',
    'segment1', 'segment2', 'segment3', 'segment4',
    'segment5', 'segment6', 'segment7',
    'account_chapter_id', 'account_sub_chapter_id'
    )
    def _compute_commitment_amount(self):
        AnalyticLine = self.env['account.analytic.line']
        IrConfig = self.env['ir.config_parameter'].sudo()

        enable_budget_control = IrConfig.get_param('tbip_base.enable_budget_control') in ['1', True, 'True']
        # control_level = IrConfig.get_param('tbip_base.control_level')
        control_level = self.env.company.control_level

        for line in self:
            domain = [
                ('is_commitment', '=', True),
                ('general_account_id.system_defined', '=', False),
            ]

            if enable_budget_control:
                if control_level == 'group' and not line.account_chapter_id:
                    line.commit = 0.0
                    continue
                elif control_level == 'sub_group' and not line.account_sub_chapter_id:
                    line.commit = 0.0
                    continue
                elif control_level == 'account' and not line.account_id:
                    line.commit = 0.0
                    continue

            if line.date_from:
                domain.append(('date', '>=', line.date_from))
            if line.date_to:
                domain.append(('date', '<=', line.date_to))

            # for i in range(1, 11):
            #     seg_field = f'segment{i}'
            #     seg_val = getattr(line, seg_field, False)
            #     if seg_val:
            #         domain.append((f'move_line_id.move_id.{seg_field}', '=', seg_val.id))
            #     else:
            #         domain.append((f'move_line_id.move_id.{seg_field}', '=', False))

            if enable_budget_control:
                if control_level == 'group' and line.account_chapter_id:
                    domain.append(('account_chapter_id', '=', line.account_chapter_id.id))
                elif control_level == 'sub_group' and line.account_sub_chapter_id:
                    domain.append(('account_sub_chapter_id', '=', line.account_sub_chapter_id.id))
                elif control_level == 'account' and line.account_id:
                    domain.append(('general_account_id', '=', line.account_id.id))
            else:
                if not line.account_chapter_id:
                    line.commit = 0.0
                    continue
                domain.append(('account_chapter_id', '=', line.account_chapter_id.id))

            analytic_lines = AnalyticLine.search(domain)

            # Budget line segments
            budget_segment_ids = {
                getattr(line, f"segment{i}").id
                for i in range(1, 11)
                if getattr(line, f"segment{i}", False)
            }

            # Keep only analytic lines whose move line analytic distribution
            # exactly matches the budget line segments
            analytic_lines = analytic_lines.filtered(
                lambda al: {
                    int(a.strip())
                    for key, percentage in (al.move_line_id.analytic_distribution or {}).items()
                    if percentage
                    for a in str(key).split(',')
                    if a.strip()
                } == budget_segment_ids
            )

            line.commit = abs(sum(analytic_lines.mapped('amount')))
    
    

    def _intervals_from_fiscal(self, fiscal, allocation_type):
        """
        Return list of (date_from, date_to) tuples based on fiscal year periods.
        """
        periods = fiscal.period_ids
        if not periods:
            return []

        intervals = []

        if allocation_type == 'month':
            # one allocation per fiscal period
            for p in periods:
                intervals.append((p.date_from, p.date_to))
                print("----------------------------intervals",intervals)

        elif allocation_type == 'quarter':
            # group every 3 periods
            for i in range(0, len(periods), 3):
                group = periods[i:i+3]
                intervals.append((group[0].date_from, group[-1].date_to))

        elif allocation_type == 'semi':
            # first half and second half
            half = len(periods) // 2
            first = periods[:half]
            second = periods[half:]
            if first:
                intervals.append((first[0].date_from, first[-1].date_to))
            if second:
                intervals.append((second[0].date_from, second[-1].date_to))

        else:
            intervals.append((fiscal.date_from, fiscal.date_to))

        return intervals

   

    
        
        
    @api.depends('planned_amount', 'practical_amount', 'commit', 'encum')
    def _compute_balance(self):
        for line in self:
            line.balance = (line.planned_amount or 0.0) - (line.practical_amount or 0.0) - (line.commit or 0.0) - (line.encum or 0.0)
        
    
       
    
    
    
