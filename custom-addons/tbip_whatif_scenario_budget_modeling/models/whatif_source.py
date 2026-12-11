from datetime import datetime, time

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.osv import expression
from odoo.tools import float_is_zero
from odoo.tools.safe_eval import datetime as safe_datetime
from odoo.tools.safe_eval import safe_eval

AMOUNT_TYPES = ("float", "monetary", "integer")
DATE_TYPES = ("date", "datetime")
GROUP_TYPES = ("many2one", "selection", "char", "boolean", "integer")


class TbipWhatifSource(models.Model):
    """Describe how to turn records of ANY model into baseline budget lines.

    Records of `model_id` are filtered by `domain` (+ optional date range),
    grouped by `group_field_id` and `amount_field_id` is summed per group.
    Each group becomes one baseline line of a budget model.
    """

    _name = "tbip.whatif.source"
    _description = "What-If Data Source"
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        help="Leave empty to share this source between companies.",
    )
    model_id = fields.Many2one(
        "ir.model",
        string="Model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False)],
    )
    model_name = fields.Char(related="model_id.model", store=True, string="Model Name")
    amount_field_id = fields.Many2one(
        "ir.model.fields",
        string="Amount Field",
        required=True,
        ondelete="cascade",
        domain="[('model_id', '=', model_id), ('ttype', 'in', %s), ('store', '=', True)]"
        % (list(AMOUNT_TYPES),),
        help="Numeric field summed to build each baseline line.",
    )
    date_field_id = fields.Many2one(
        "ir.model.fields",
        string="Date Field",
        ondelete="set null",
        domain="[('model_id', '=', model_id), ('ttype', 'in', %s), ('store', '=', True)]"
        % (list(DATE_TYPES),),
        help="Used to restrict records to the budget period.",
    )
    group_field_id = fields.Many2one(
        "ir.model.fields",
        string="Group By",
        ondelete="set null",
        domain="[('model_id', '=', model_id), ('ttype', 'in', %s), ('store', '=', True)]"
        % (list(GROUP_TYPES),),
        help="One baseline line is created per value of this field. "
        "Leave empty to create a single line.",
    )
    domain = fields.Char(default="[]", help="Records of the model taken into account.")
    sign = fields.Selection(
        [("normal", "As is"), ("invert", "Inverted (x -1)")],
        default="normal",
        required=True,
        help="Invert the sign of the amounts, e.g. for credit balances of income accounts.",
    )
    line_type_mode = fields.Selection(
        [
            ("revenue", "Always Revenue"),
            ("cost", "Always Cost"),
            ("sign", "By Sign (positive = revenue, negative = cost)"),
        ],
        string="Line Type",
        default="revenue",
        required=True,
    )
    is_variable = fields.Boolean(
        string="Variable (volume-driven)",
        default=True,
        help="Default value of the 'Variable' flag of the generated lines.",
    )
    label_prefix = fields.Char(help="Optional prefix added to the generated line labels.")
    action_id = fields.Many2one(
        "ir.actions.act_window",
        string="Contextual Action",
        readonly=True,
        copy=False,
        help="'What-If Budget' entry added to the Action menu of the model.",
    )
    note = fields.Text()

    # ------------------------------------------------------------------
    # Constraints / onchanges
    # ------------------------------------------------------------------
    @api.constrains("model_id", "amount_field_id", "date_field_id", "group_field_id")
    def _check_fields_model(self):
        for source in self:
            for field in (source.amount_field_id, source.date_field_id, source.group_field_id):
                if field and field.model_id != source.model_id:
                    raise ValidationError(
                        _("Field %(field)s does not belong to model %(model)s.",
                          field=field.name, model=source.model_id.model)
                    )
            if source.amount_field_id.ttype not in AMOUNT_TYPES:
                raise ValidationError(_("The amount field must be numeric."))

    @api.onchange("model_id")
    def _onchange_model_id(self):
        for source in self:
            if source.amount_field_id.model_id != source.model_id:
                source.amount_field_id = False
            if source.date_field_id.model_id != source.model_id:
                source.date_field_id = False
            if source.group_field_id.model_id != source.model_id:
                source.group_field_id = False
            source.domain = "[]"

    def unlink(self):
        self.action_id.sudo().unlink()
        return super().unlink()

    # ------------------------------------------------------------------
    # Data extraction
    # ------------------------------------------------------------------
    def _get_eval_context(self):
        return {
            "uid": self.env.uid,
            "user": self.env.user,
            "company_id": self.env.company.id,
            "company_ids": self.env.companies.ids,
            "datetime": safe_datetime,
            "context_today": lambda: fields.Date.context_today(self),
        }

    def _build_domain(self, extra_domain=None, date_from=None, date_to=None, company=None):
        self.ensure_one()
        model = self.env[self.model_name]
        try:
            base_domain = list(safe_eval(self.domain or "[]", self._get_eval_context()))
        except Exception as err:  # noqa: BLE001 - surface any domain error to the user
            raise UserError(
                _("Invalid domain on data source %(name)s: %(error)s", name=self.name, error=err)
            ) from err
        domains = [base_domain]
        if self.date_field_id:
            fname = self.date_field_id.name
            is_datetime = self.date_field_id.ttype == "datetime"
            if date_from:
                value = datetime.combine(date_from, time.min) if is_datetime else date_from
                domains.append([(fname, ">=", value)])
            if date_to:
                value = datetime.combine(date_to, time.max) if is_datetime else date_to
                domains.append([(fname, "<=", value)])
        company_field = model._fields.get("company_id")
        if (
            company
            and company_field
            and company_field.store
            and company_field.type == "many2one"
            and company_field.comodel_name == "res.company"
        ):
            domains.append([("company_id", "in", [company.id, False])])
        if extra_domain:
            domains.append(list(extra_domain))
        return expression.AND(domains)

    def _group_key(self, value):
        if not self.group_field_id:
            return "all"
        ttype = self.group_field_id.ttype
        if ttype == "many2one":
            return str(value.id) if value else "none"
        if ttype == "boolean":
            return str(bool(value))
        if value is None or value is False or value == "":
            return "none"
        return str(value)

    def _group_label(self, model, value):
        field = self.group_field_id
        if not field:
            label = self.name
        elif field.ttype == "many2one":
            if value:
                try:
                    label = value.display_name
                except AccessError:
                    label = value.sudo().display_name
            else:
                label = _("Undefined")
        elif field.ttype == "selection":
            selection = dict(model._fields[field.name]._description_selection(self.env))
            label = selection.get(value) or _("Undefined")
        elif field.ttype == "boolean":
            label = _("Yes") if value else _("No")
        elif value is None or value is False or value == "":
            label = _("Undefined")
        else:
            label = str(value)
        if self.label_prefix and field:
            label = "%s / %s" % (self.label_prefix, label)
        elif self.label_prefix:
            label = self.label_prefix
        return label

    def _fetch_groups(self, extra_domain=None, date_from=None, date_to=None, company=None):
        """Return a list of baseline line values computed from the source model."""
        self.ensure_one()
        if not self.model_name or self.model_name not in self.env:
            raise UserError(_("Model %s is not available.", self.model_name or "?"))
        model = self.env[self.model_name]
        model.browse().check_access("read")
        domain = self._build_domain(extra_domain, date_from, date_to, company)
        amount_name = self.amount_field_id.name
        groupby = [self.group_field_id.name] if self.group_field_id else []
        rows = model._read_group(domain, groupby=groupby, aggregates=["%s:sum" % amount_name])
        multiplier = -1.0 if self.sign == "invert" else 1.0
        result = []
        for row in rows:
            if groupby:
                value, total = row
            else:
                value, total = False, row[0]
            amount = float(total or 0.0) * multiplier
            if float_is_zero(amount, precision_digits=6):
                continue
            if self.line_type_mode == "sign":
                line_type = "revenue" if amount > 0 else "cost"
                amount = abs(amount)
            else:
                line_type = self.line_type_mode
            result.append({
                "source_key": self._group_key(value),
                "name": self._group_label(model, value),
                "amount": amount,
                "line_type": line_type,
                "is_variable": self.is_variable,
            })
        return result

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_add_contextual_action(self):
        """Add a 'What-If Budget' entry in the Action menu of the source model."""
        self.check_access("write")
        view = self.env.ref("tbip_whatif_scenario_budget_modeling.tbip_whatif_load_wizard_view_form")
        group = self.env.ref("tbip_whatif_scenario_budget_modeling.group_tbip_whatif_user")
        for source in self.filtered(lambda s: not s.action_id):
            source.action_id = self.env["ir.actions.act_window"].sudo().create({
                "name": _("What-If Budget: %s", source.name),
                "res_model": "tbip.whatif.load.wizard",
                "view_mode": "form",
                "view_id": view.id,
                "target": "new",
                "binding_model_id": source.model_id.id,
                "binding_view_types": "list,form",
                "context": repr({"default_source_id": source.id}),
                "groups_id": [Command.set(group.ids)],
            })
        return True

    def action_remove_contextual_action(self):
        self.check_access("write")
        self.action_id.sudo().unlink()
        return True

    def action_preview(self):
        """Show how many groups/lines the source currently produces."""
        self.ensure_one()
        groups = self._fetch_groups(company=self.env.company)
        total = sum(g["amount"] if g["line_type"] == "revenue" else -g["amount"] for g in groups)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Data Source Preview"),
                "message": _(
                    "%(count)s line(s) would be generated (net %(total).2f), all periods.",
                    count=len(groups), total=total,
                ),
                "type": "info",
                "sticky": False,
            },
        }

    @api.model
    def action_create_accounting_presets(self):
        """Create ready-to-use sources on journal items (requires Accounting)."""
        if "account.move.line" not in self.env:
            raise UserError(_("The Accounting / Invoicing (account) module is not installed."))
        ir_model = self.env["ir.model"]._get("account.move.line")
        model_fields = self.env["ir.model.fields"]
        amount = model_fields._get("account.move.line", "balance")
        date = model_fields._get("account.move.line", "date")
        group = model_fields._get("account.move.line", "account_id")
        presets = [
            {
                "name": _("Accounting: Income"),
                "domain": "[('parent_state', '=', 'posted'), "
                "('account_id.account_type', 'in', ['income', 'income_other'])]",
                "sign": "invert",
                "line_type_mode": "revenue",
                "is_variable": True,
            },
            {
                "name": _("Accounting: Cost of Revenue"),
                "domain": "[('parent_state', '=', 'posted'), "
                "('account_id.account_type', '=', 'expense_direct_cost')]",
                "sign": "normal",
                "line_type_mode": "cost",
                "is_variable": True,
            },
            {
                "name": _("Accounting: Operating Expenses"),
                "domain": "[('parent_state', '=', 'posted'), "
                "('account_id.account_type', 'in', ['expense', 'expense_depreciation'])]",
                "sign": "normal",
                "line_type_mode": "cost",
                "is_variable": False,
            },
        ]
        for vals in presets:
            exists = self.with_context(active_test=False).search(
                [("model_id", "=", ir_model.id), ("name", "=", vals["name"])], limit=1
            )
            if not exists:
                self.create(dict(
                    vals,
                    model_id=ir_model.id,
                    amount_field_id=amount.id,
                    date_field_id=date.id,
                    group_field_id=group.id,
                ))
        return self.env["ir.actions.act_window"]._for_xml_id(
            "tbip_whatif_scenario_budget_modeling.tbip_whatif_source_action"
        )
