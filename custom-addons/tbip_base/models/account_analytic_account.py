from odoo import fields, models, api, _
from odoo.exceptions import ValidationError, UserError

class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"
    

    block_entries = fields.Boolean("Block Entries")

    plan_segment = fields.Selection(
        related="plan_id.segments",
        store=False,
        readonly=True,
    )

    parent_id = fields.Many2one(
        'account.analytic.account',
        string="Parent Analytic Account",
        ondelete='restrict',
        help='Parent analytic account'
    )   
    parent_domain = fields.Char(
        compute="_compute_parent_domain",
        store=False
    )
    
    child_org_ids = fields.One2many(
        'account.analytic.account',
        'parent_id',
        string='Child Accounts',
        help='Child analytic accounts under this parent'
    )
    child_ids = fields.One2many(
        'account.analytic.account',
        'parent_id',
        string='Child Analytic Accounts',
        help='Child analytic accounts under this parent',
        copy=True,
    )

    is_parent_child = fields.Boolean(
        string='Is Parent/Child',
        help='Indicates whether this analytic account is part of a hierarchy.'
    )
    


    parent_path = fields.Char(index=True)
    
    complete_name = fields.Char(
        compute="_compute_complete_name", recursive=True, store=True, translate=True
    )

    @api.depends("child_ids.line_ids.amount")
    def _compute_debit_credit_balance(self):
        """
        Warning, this method overwrites the standard because the hierarchy
        of analytic account changes
        """
        res = super()._compute_debit_credit_balance()

        ResCurrency = self.env["res.currency"]
        AccountAnalyticLine = self.env["account.analytic.line"]
        user_currency_id = self.env.user.company_id.currency_id

        # Re-compute only accounts with children
        for account in self.filtered("child_ids"):
            domain = [("account_id", "child_of", account.id)]

            credit_groups = AccountAnalyticLine.read_group(
                domain=domain + [("amount", ">=", 0.0)],
                fields=["currency_id", "amount"],
                groupby=["currency_id"],
                lazy=False,
            )
            credit = sum(
                map(
                    lambda x: ResCurrency.browse(x["currency_id"][0])._convert(
                        x["amount"],
                        user_currency_id,
                        self.env.user.company_id,
                        fields.Date.today(),
                    ),
                    credit_groups,
                )
            )

            debit_groups = AccountAnalyticLine.read_group(
                domain=domain + [("amount", "<", 0.0)],
                fields=["currency_id", "amount"],
                groupby=["currency_id"],
                lazy=False,
            )
            debit = sum(
                map(
                    lambda x: ResCurrency.browse(x["currency_id"][0])._convert(
                        x["amount"],
                        user_currency_id,
                        self.env.user.company_id,
                        fields.Date.today(),
                    ),
                    debit_groups,
                )
            )

            account.debit = abs(debit)
            account.credit = credit
            account.balance = account.credit - account.debit
        return res

    @api.constrains("parent_id")
    def check_recursion(self):
        if self._has_cycle():
            raise UserError(_("You can not create recursive analytic accounts."))
        return True

    @api.onchange("parent_id")
    def _onchange_parent_id(self):
        for account in self:
            account.partner_id = account.parent_id.partner_id

    # @api.depends("name", "parent_id.complete_name")
    # @api.depends_context("lang")                       # ← the missing piece
    # def _compute_complete_name(self):
    #    for account in self:
    #         if account.parent_id:
    #             account.complete_name = "%s / %s" % (
    #                 account.parent_id.complete_name, account.name,
    #             )
    #         else:
    #             account.complete_name = account.name


    @api.depends("name", "parent_id.complete_name")
    def _compute_complete_name(self):
        for account in self:
            # prefetch_fields=False: when a parent isn't in cache, load only the
            # field being read. Otherwise Odoo loads complete_name too, which forces
            # the pending complete_name recomputes to run nested inside this one
            # -> RecursionError on bulk writes/imports.
            current = account.with_context(prefetch_fields=False)
            names, seen = [], set()
            while current and current.id not in seen:
                seen.add(current.id)
                if current.name:
                    names.append(current.name)
                current = current.parent_id
            account.complete_name = " / ".join(reversed(names))

    
    @api.constrains("active")
    def check_parent_active(self):
        for account in self.filtered(
            lambda a: a.active
            and a.parent_id
            and a.parent_id not in self
            and not a.parent_id.active
        ):
            raise UserError(
                _("Please activate first parent account %s")
                % account.parent_id.complete_name
            )

    @api.depends("complete_name", "code", "partner_id.commercial_partner_id.name")
    def _compute_display_name(self):
        for analytic in self:
            name = analytic.complete_name
            if analytic.code:
                name = f"[{analytic.code}] {name}"
            if analytic.partner_id:
                name = _("%(name)s - %(partner)s") % {
                    "name": name,
                    "partner": analytic.partner_id.commercial_partner_id.name,
                }
            analytic.display_name = name

    def write(self, vals):
        if vals.get("active") is False:
            self.mapped("child_ids").write({"active": False})
    
        res = super().write(vals)
    
        if "parent_id" in vals:
            self.is_parent_child = True
    
        return res
    
    
    @api.model
    def get_child_dept(self, analytic_id, model):
        """Fetch hierarchical data for the org chart widget."""
        model_id = self.env['ir.model'].search([('model', '=', model)])
        analytic = self.env[model_id.model].browse(analytic_id)

        parent = analytic.parent_id
        child_data = [{'name': child.name, 'id': child.id} for child in analytic.child_ids]

        result = {
            'parent': {
                'name': parent.name,
                'id': parent.id
            } if parent else None,
            'self': analytic.name,
            'child': child_data
        }
        return result

    @api.model_create_multi
    def create(self, vals_list):
        res = super(AccountAnalyticAccount, self).create(vals_list)
        for record in res:
            record.is_parent_child = bool(record.parent_id or record.child_ids)
        return res

    def write(self, values):
        res = super(AccountAnalyticAccount, self).write(values)
        if 'parent_id' in values:
            self.is_parent_child = True
        return res

    @api.depends('plan_id')
    def _compute_parent_domain(self):
        for rec in self:
            domain = [
                # ('id', '!=', rec.id),
                ('plan_id', '=', rec.plan_id.id),
                ('company_id', '=', rec.company_id.id or self.env.company.id),
            ]
            rec.parent_domain = str(domain)

    @api.constrains('code','plan_id')
    def _check_unique_reference_per_plan_company(self):
        for rec in self:
            if rec.code:
                duplicate = self.search([
                    ('id', '!=', rec.id),
                    ('plan_id', '=', rec.plan_id.id),
                    ('company_id', '=', rec.company_id.id),
                    ('code', '=', rec.code),
                ], limit=1)
                if duplicate:
                    raise ValidationError("Reference should be unique!")