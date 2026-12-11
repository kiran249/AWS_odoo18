from odoo import models, fields, api
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval, time as safe_time
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
import re
import logging

from odoo.tools.image import image_data_uri
from collections import OrderedDict

_logger = logging.getLogger(__name__)


# Monetary display format (K / M / B). The selected format arrives in the
# report context (`monetary_format`) from statement_print_current_view.js,
# with the hidden `monetary_format` field on budget.statement as fallback.
# No K/M/B suffix is rendered on values; the scale is stated once via
# _get_monetary_format_note().
MONETARY_FORMAT_DIVISORS = {
    'default': {'divisor': 1},
    'k': {'divisor': 1000},
    'm': {'divisor': 1000000},
    'b': {'divisor': 1000000000},
}


PRINT_FLAG_FIELD = 'include_in_statement_report'

ALL_O2M = {
    'revenue_line_ids',
    'expenditure_line_ids',
    'recurrent_expenditure_line_ids',
    'capital_expenditure_line_ids',
    'extra_budgetary_fund_revenue_line_ids',
    'extra_budgetary_fund_line_ids',
    'summary_line_ids',
    'general_line_ids',
    'additional_details_ids',
}

ALL_CUSTOM_CHAR = {
    'revenue_statement_content',
    'recurrent_expenditure_content',
    'capital_expenditure_content',
    'ebf_revenue_content',
    'extra_budgetary_content',
    'statement_summary_content',
    'additional_details_content',
}

# Default statement amount columns (Revenue / Expenditure / Summary tables)
STATEMENT_AMT_FIELDS = [
    'fy_minus_2_approved',
    'fy_minus_1_approved',
    'fy_approved',
    'fy_plus_1_approved',
    'fy_plus_2_approved',
]

# Additional Details amount columns (Requested x3, Approved x3)
AD_AMT_FIELDS = [
    'current_year_approved',
    'plus_1_approved',
    'plus_2_approved',
    'current_year_approved_final',
    'plus_1_approved_final',
    'plus_2_approved_final',
]


class BudgetStatementPlaceholderRecurrent(models.Model):
    """T1/T2 Recurrent, Recurrent Consolidated, EBF, State Recurrent Consolidated.
    Visible tabs: Revenue Statement | Recurrent Expenditure Statement |
    Additional Details.
    """

    _name = 'budget.statement.placeholder.recurrent'
    _inherit = 'budget.statement'
    _description = 'Budget Statement Placeholder (Recurrent)'

    _allowed_o2m = {
        'revenue_line_ids',
        'expenditure_line_ids',
        'additional_details_ids',
    }

    _allowed_char = {
        'revenue_statement_content',
        'recurrent_expenditure_content',
        'additional_details_content',
    }

    def fields_get(self, allfields=None, attributes=None):
        res = super().fields_get(
            allfields=allfields,
            attributes=attributes
        )

        for f in ALL_O2M - self._allowed_o2m:
            res.pop(f, None)

        for f in ALL_CUSTOM_CHAR - self._allowed_char:
            res.pop(f, None)

        return res


class BudgetStatementPlaceholderCapital(models.Model):
    """T1 Capital, State Capital Consolidated.
    Visible tab: Capital Expenditure Statement only
    (uses expenditure_line_ids).
    """

    _name = 'budget.statement.placeholder.capital'
    _inherit = 'budget.statement'
    _description = 'Budget Statement Placeholder (Capital)'

    _allowed_o2m = {
        'expenditure_line_ids',
        'additional_details_ids',
    }

    _allowed_char = {
        'capital_expenditure_content',
        'additional_details_content',
    }

    def fields_get(self, allfields=None, attributes=None):
        res = super().fields_get(
            allfields=allfields,
            attributes=attributes
        )

        for f in ALL_O2M - self._allowed_o2m:
            res.pop(f, None)

        for f in ALL_CUSTOM_CHAR - self._allowed_char:
            res.pop(f, None)

        return res


class BudgetStatementPlaceholderOverall(models.Model):
    """Consolidation - Recurrent and Capital
    (menu_category='overall_consolidated').

    Visible tabs:
        Revenue Statement
        Recurrent Expenditure Statement
        Additional Details
    """

    _name = 'budget.statement.placeholder.overall'
    _inherit = 'budget.statement'
    _description = 'Budget Statement Placeholder (Overall Consolidated)'

    _allowed_o2m = {
        'revenue_line_ids',
        'expenditure_line_ids',
        'additional_details_ids',
    }

    _allowed_char = {
        'revenue_statement_content',
        'recurrent_expenditure_content',
        'additional_details_content',
    }

    def fields_get(self, allfields=None, attributes=None):
        res = super().fields_get(
            allfields=allfields,
            attributes=attributes
        )

        for f in ALL_O2M - self._allowed_o2m:
            res.pop(f, None)

        for f in ALL_CUSTOM_CHAR - self._allowed_char:
            res.pop(f, None)

        return res


class BudgetStatementPlaceholderState(models.Model):
    """Generation of State Budget Statement
    (menu_category='state_budget_statement').

    Visible tabs:
        Revenue
        Recurrent Expenditure
        Capital Expenditure
        EBF Revenue
        EBF Expenditure
        Additional Details
    """

    _name = 'budget.statement.placeholder.state'
    _inherit = 'budget.statement'
    _description = 'Budget Statement Placeholder (State Budget Statement)'

    _allowed_o2m = {
        'revenue_line_ids',
        'recurrent_expenditure_line_ids',
        'capital_expenditure_line_ids',
        'extra_budgetary_fund_revenue_line_ids',
        'extra_budgetary_fund_line_ids',
        'additional_details_ids',
    }

    _allowed_char = {
        'revenue_statement_content',
        'recurrent_expenditure_content',
        'capital_expenditure_content',
        'ebf_revenue_content',
        'extra_budgetary_content',
        'statement_summary_content',
        'additional_details_content',
    }

    def fields_get(self, allfields=None, attributes=None):
        res = super().fields_get(
            allfields=allfields,
            attributes=attributes
        )

        for f in ALL_O2M - self._allowed_o2m:
            res.pop(f, None)

        for f in ALL_CUSTOM_CHAR - self._allowed_char:
            res.pop(f, None)

        return res


# ---------------------------------------------------------------------------
# Extension of budget.statement
# ---------------------------------------------------------------------------

class BudgetStatement(models.Model):
    _name = 'budget.statement'
    _inherit = ['budget.statement', 'pdf.template.mixin']

    model_name = fields.Char(
        compute='_compute_model_name'
    )

    pdf_template_id = fields.Many2one('pdf.template', domain="[('model_id.model', '=', model_name)]")

    # Hidden on the form (intentionally not added to any view). Kept in sync
    # with the global (systray) monetary format dropdown by
    # statement_print_current_view.js and used by the PDF report.
    monetary_format = fields.Selection(
        selection=[
            ('default', 'Default'),
            ('k', 'K'),
            ('m', 'M'),
            ('b', 'B'),
        ],
        string='Monetary Format',
        default='default',
        copy=False,
    )

    statement_summary_content = fields.Char(
        string="Statement Summary"
    )

    revenue_statement_content = fields.Char(
        string="Revenue Statement"
    )

    recurrent_expenditure_content = fields.Char(
        string="Recurrent Expenditure Statement"
    )

    capital_expenditure_content = fields.Char(
        string="Capital Expenditure Statement"
    )

    # EBF Revenue Statement tab -> extra_budgetary_fund_revenue_line_ids
    ebf_revenue_content = fields.Char(
        string="EBF Revenue Statement"
    )

    # EBF Expenditure Statement tab -> extra_budgetary_fund_line_ids
    # (field name kept for backward compatibility with existing templates)
    extra_budgetary_content = fields.Char(
        string="EBF Expenditure Statement"
    )

    # Additional Details tab -> additional_details_ids
    additional_details_content = fields.Char(
        string="Additional Details"
    )

    @api.depends()
    def _compute_additional_details_row_col_count(self):
        company_allowed_plans = self.env.company.allowed_analytic_plan_ids
        visible_segments = 0
        for i in range(1, 11):
            plan = self.env['account.analytic.plan'].search(
                [('segments', '=', f'segment{i}')], limit=1
            )
            if plan and plan in company_allowed_plans:
                visible_segments += 1

        for rec in self:
            # Print? + visible segments + Account + Ceiling Type
            rec.additional_details_row_col_count = visible_segments + 3

    @api.onchange('pdf_template_id')
    def _onchange_pdf_template_id(self):
        for rec in self:
            if rec.pdf_template_id:
                rec.general_content = self._normalise_template_html(rec.pdf_template_id.body_html)

    @staticmethod
    def _normalise_template_html(html):
        if not html: return html
        for p in [r'(?is)<!doctype[^>]*>', r'(?is)</?html[^>]*>', r'(?is)<head\b.*?</head>', r'(?is)</?body[^>]*>']:
            html = re.sub(p, '', html)
        return html.strip()

    @api.model_create_multi
    def create(self, vals_list):
        for v in vals_list:
            if v.get('pdf_template_id') and not v.get('general_content'):
                t = self.env['pdf.template'].browse(v['pdf_template_id'])
                v['general_content'] = self._normalise_template_html(t.body_html) or ''
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('pdf_template_id') and 'general_content' not in vals:
            t = self.env['pdf.template'].browse(vals['pdf_template_id'])
            vals['general_content'] = self._normalise_template_html(t.body_html) or ''
        return super().write(vals)

    @api.depends(
        'menu_category',
        'value_type'
    )
    def _compute_model_name(self):
        for rec in self:

            menu = rec.menu_category or ''
            vtype = rec.value_type or ''

            if menu == 'state_budget_statement':
                rec.model_name = 'budget.statement.placeholder.state'

            elif menu == 'overall_consolidated':
                rec.model_name = 'budget.statement.placeholder.overall'

            elif (
                menu == 'state_capital_consolidated'
                or vtype in ('capital', 'state_capital')
            ):
                rec.model_name = 'budget.statement.placeholder.capital'

            else:
                # T1/T2 Recurrent, Recurrent Consolidated, EBF,
                # State Recurrent Consolidated
                rec.model_name = 'budget.statement.placeholder.recurrent'

    # -----------------------------------------------------------------------
    # HTML / live view state helpers
    # -----------------------------------------------------------------------

    PRINT_FLAG_FIELD = 'include_in_statement_report'

    def _get_print_selected_ids(self, records):
        """Return the set of ticked (Print?) record IDs for a partial selection.

        Three-state logic:
            - None ticked -> None  (print everything)
            - All ticked  -> None  (print everything)
            - Some ticked -> set() of ticked IDs (print only those)
        """

        if not records or self.PRINT_FLAG_FIELD not in records._fields:
            return None

        selected = records.filtered(
            lambda r: r[self.PRINT_FLAG_FIELD]
        )

        if not selected or len(selected) == len(records):
            return None

        return set(selected.ids)

    def _filter_eval_context(self):
        return {
            'uid': self.env.uid,
            'user': self.env.user,
            'time': safe_time,
            'datetime': datetime,
            'date': date,
            'relativedelta': relativedelta,
            'context_today': (
                lambda: fields.Date.context_today(self)
            ),
            'current_date': fields.Date.today(),
            'today': fields.Date.today(),
            'now': fields.Datetime.now(),
        }

    def _apply_domain(self, records, domain):
        """Apply the current UI search domain to the records."""

        try:

            if isinstance(domain, str):
                domain = safe_eval(
                    domain or '[]',
                    self._filter_eval_context()
                )

            if not domain:
                return records

            full_domain = expression.AND([
                [('id', 'in', records.ids)],
                domain,
            ])

            allowed_ids = set(
                self.env[records._name].sudo().search(full_domain).ids
            )

            return records.filtered(
                lambda r: r.id in allowed_ids
            )

        except Exception as e:

            _logger.warning(
                "Could not apply statement domain %r: %s",
                domain,
                e,
            )

            return records

    def _normalise_group_fields(
        self,
        model_name,
        group_by
    ):
        """Convert the UI group-by values into real model fields."""

        if not group_by:
            return []

        if isinstance(group_by, str):
            group_by = [group_by]

        try:
            line_fields = self.env[model_name].sudo()._fields
        except Exception:
            return []

        result = []

        for group_field in group_by:
            # field / field:asc / field:desc
            base = group_field.split(':')[0]

            if base in line_fields:
                result.append(base)

        return result

    def _get_view_state(
        self,
        o2m_field,
        records
    ):
        """Return records, group-by fields and fold nodes for this field.

        The JavaScript sends the state separately for every one2many field,
        so each tab (including additional_details_ids) has independent state.
        """

        self.ensure_one()

        if not records:
            return records, [], None

        ctx = self.env.context

        raw_domain = ctx.get('report_line_domain', {})
        raw_groupby = ctx.get('report_line_groupby', {})
        raw_fold = ctx.get('report_line_fold', {})

        domain = (
            raw_domain.get(o2m_field)
            if isinstance(raw_domain, dict)
            else raw_domain
        )

        groupby = (
            raw_groupby.get(o2m_field)
            if isinstance(raw_groupby, dict)
            else raw_groupby
        )

        fold = (
            raw_fold.get(o2m_field)
            if isinstance(raw_fold, dict)
            else raw_fold
        )

        # Apply the same search/domain used in the UI.
        if domain:
            records = self._apply_domain(records, domain)

        group_fields = (
            self._normalise_group_fields(records._name, groupby)
            if records
            else []
        )

        return records, group_fields, fold

    def _match_fold_node(
        self,
        sub_ids,
        nodes,
        label=None
    ):
        """Match a fold node by ID overlap first,
        then by displayed label as fallback.
        """

        if not nodes or not isinstance(nodes, list):
            return None

        best = None
        best_overlap = 0

        # First try record ID matching.
        for node in nodes:

            node_ids = set(node.get('ids') or [])
            overlap = len(node_ids & sub_ids)

            if overlap > best_overlap:
                best_overlap = overlap
                best = node

        if best_overlap:
            return best

        # Collapsed groups may not have child IDs -> label fallback.
        if label:

            label_str = str(label).strip()

            for node in nodes:

                node_label = str(
                    node.get('label')
                    or node.get('key')
                    or ''
                ).strip()

                if not node_label:
                    continue

                if (
                    node_label == label_str
                    or label_str.endswith(node_label)
                    or node_label.endswith(label_str)
                    or node_label in label_str
                    or label_str in node_label
                ):
                    return node

        return None

    def _order_groups_by_fold_nodes(
        self,
        groups,
        nodes
    ):
        """Reorder backend groups to match the exact order captured
        from the UI (record IDs first, then label). Unmatched groups are
        appended in their original backend order.
        """

        if not nodes:
            return list(groups.values())

        ordered = []
        used_keys = set()

        # 1. Match groups using record IDs.
        for node in nodes:

            node_ids = set(node.get('ids') or [])

            if not node_ids:
                continue

            best_key = None
            best_overlap = 0

            for key, data in groups.items():

                if key in used_keys:
                    continue

                group_ids = set(data.get('ids') or [])
                overlap = len(group_ids & node_ids)

                if overlap > best_overlap:
                    best_overlap = overlap
                    best_key = key

            if best_key is not None and best_overlap:
                ordered.append(groups[best_key])
                used_keys.add(best_key)

        # 2. Collapsed groups -> match using the displayed label.
        for node in nodes:

            node_label = str(node.get('label') or '').strip()

            if not node_label:
                continue

            for key, data in groups.items():

                if key in used_keys:
                    continue

                group_label = str(data.get('label') or '').strip()

                if not group_label:
                    continue

                if (
                    group_label == node_label
                    or group_label.endswith(node_label)
                    or node_label.endswith(group_label)
                    or group_label in node_label
                    or node_label in group_label
                ):
                    ordered.append(data)
                    used_keys.add(key)
                    break

        # 3. Append any backend groups that could not be matched.
        for key, data in groups.items():
            if key not in used_keys:
                ordered.append(data)

        return ordered

    def _group_label(
        self,
        rec,
        field
    ):
        """Return grouping key and readable label."""

        val = rec[field]

        # Many2one / relational field
        if hasattr(val, '_name'):
            return (
                val.id if val else False,
                val.display_name if val else self.env._('Undefined')
            )

        # Empty value
        if val in (False, None, ''):
            return (False, self.env._('Undefined'))

        fdef = rec._fields.get(field)

        # Selection field
        if fdef and fdef.type == 'selection':
            sel = dict(fdef._description_selection(rec.env))
            return (val, sel.get(val, str(val)))

        return (val, str(val))

    def _sum_amounts(
        self,
        recs,
        amt_fields=None
    ):
        """Calculate totals for the given amount fields
        (defaults to the statement FY columns)."""

        AMT_FIELDS = amt_fields or STATEMENT_AMT_FIELDS

        totals = {field: 0.0 for field in AMT_FIELDS}

        for record in recs:
            for field in AMT_FIELDS:
                totals[field] += getattr(record, field, 0) or 0

        return totals

    def _render_statement_groups(
        self,
        records,
        group_fields,
        fold_nodes,
        row_fn,
        col_count,
        td,
        depth=0,
        selected_ids=None,
        amt_fields=None,
        blank_colspan=6,
    ):
        """Recursively render grouped records, respecting the UI
        fold/unfold state and the Print? selection.

        - Expanded group : only ticked lines are printed (when a partial
                           selection exists); group totals follow the
                           printed lines. Expanded groups with no ticked
                           lines are skipped.
        - Collapsed group: header row only, with the totals of all its
                           lines (same as what the user sees in the UI).

        amt_fields    : amount columns to total (default: statement FY cols)
        blank_colspan : non-amount columns minus the label cell
                        (statement tables: 7 - 1 = 6,
                         additional details: 6 - 1 = 5)
        """

        # Leaf level: plain rows, filtered by the Print? selection.
        if not group_fields:

            if selected_ids is not None:
                records = records.filtered(
                    lambda r: r.id in selected_ids
                )

            return ''.join(
                row_fn(record, depth)
                for record in records
            )

        field = group_fields[0]

        # Build backend groups.
        groups = OrderedDict()

        for record in records:

            key, label = self._group_label(record, field)

            if key not in groups:
                groups[key] = {
                    'label': label,
                    'ids': [],
                }

            groups[key]['ids'].append(record.id)

        # Determine if we have explicit fold information.
        any_expanded = (
            fold_nodes is not None
            and any(
                node.get('expanded') and node.get('ids')
                for node in (fold_nodes or [])
            )
        )

        # Preserve the exact order captured from the UI.
        ordered_groups = self._order_groups_by_fold_nodes(
            groups,
            fold_nodes
        )

        AMT_FIELDS = amt_fields or STATEMENT_AMT_FIELDS

        def fmt(value):
            # Selected K / M / B monetary display format (presentation only).
            try:
                return self._format_monetary_value(value)
            except Exception:
                return '0.00'

        out = ''

        for data in ordered_groups:

            ids = set(data['ids'])

            sub = records.filtered(
                lambda r, ids=ids: r.id in ids
            )

            indent = depth * 16
            label_text = data['label']

            # Fold state (decided BEFORE rendering the header so the
            # totals can follow the Print? selection).
            if fold_nodes is None:

                # No fold state supplied -> expanded, like a normal list.
                expanded = True
                child_nodes = None

            else:

                matched = self._match_fold_node(
                    ids,
                    fold_nodes,
                    label=label_text
                )

                if matched is not None:
                    expanded = bool(matched.get('expanded'))
                    child_nodes = matched.get('children')
                else:
                    # Fallback behavior used by Budget Circular.
                    expanded = not any_expanded
                    child_nodes = None

            # Print? selection applies to expanded groups only.
            visible = sub

            if expanded and selected_ids is not None:

                visible = sub.filtered(
                    lambda r: r.id in selected_ids
                )

                if not visible:
                    # Nothing ticked inside this group -> skip it.
                    continue

            # Group summary row.
            totals = self._sum_amounts(visible, AMT_FIELDS)

            blank = f'<td style="{td}" colspan="{blank_colspan}"></td>'

            amt_cells = ''.join(
                f'<td style="{td} text-align:right;">'
                f'{fmt(totals[f])}'
                f'</td>'
                for f in AMT_FIELDS
            )

            out += (
                f'<tr style="font-weight:bold; background:#f5f5f5;">'
                f'<td style="{td} padding-left:{5 + indent}px;">'
                f'{label_text}'
                f'</td>'
                f'{blank}'
                f'{amt_cells}'
                f'</tr>'
            )

            # Render children only when expanded.
            if expanded:

                out += self._render_statement_groups(
                    visible,
                    group_fields[1:],
                    child_nodes,
                    row_fn,
                    col_count,
                    td,
                    depth + 1,
                    selected_ids=selected_ids,
                    amt_fields=amt_fields,
                    blank_colspan=blank_colspan,
                )

        return out

    def _build_statement_table(
        self,
        records,
        o2m_field=None
    ):
        """Build the Statement PDF table from the current UI state."""

        year = (
            self.fiscal_year_id.date_from.year
            if (
                self.fiscal_year_id
                and self.fiscal_year_id.date_from
            )
            else False
        )

        if year:
            label_minus_2 = str(year - 2)
            label_minus_1 = str(year - 1)
            label_current = str(year)
            label_plus_1 = str(year + 1)
            label_plus_2 = str(year + 2)
        else:
            label_minus_2, label_minus_1 = self.env._("FY-2"), self.env._("FY-1")
            label_current = self.env._("FY")
            label_plus_1, label_plus_2 = self.env._("FY+1"), self.env._("FY+2")

        def fmt(value):
            # Selected K / M / B monetary display format (presentation only).
            try:
                return self._format_monetary_value(value)
            except Exception:
                return '0.00'

        def get_account_display(account):

            if not account:
                return ''

            acc = account.sudo().with_context(show_parent_account=True)

            code = acc.code or ''
            name = acc.name or ''

            return f"{code} {name}".strip() if code else name

        def get_display(record, field):

            val = getattr(record, field, None)

            if not val:
                return ''

            return val.sudo().display_name or ''

        # Each th/td has its own border so the grid renders correctly
        # in wkhtmltopdf with border-collapse: collapse.
        th_style = (
            "padding:6px; "
            "border:1px solid #555; "
            "text-align:left; "
            "font-weight:bold;"
        )

        td_style = (
            "padding:5px; "
            "border:1px solid #555; "
            "vertical-align:top;"
        )

        td_num_style = (
            "padding:5px; "
            "border:1px solid #555; "
            "text-align:right; "
            "vertical-align:top;"
        )

        table_style = (
            "width:100%; "
            "border-collapse:collapse; "
            "table-layout:fixed; "
            "border:1px solid #555;"
        )

        html = f"""
        <div style="margin-top:10px;
                    margin-bottom:10px;
                    font-size:11px;">

            {self._get_monetary_format_note_html()}
            <table style="{table_style}">

                <thead style="background:#f0f0f0;">

                    <tr>
                        <th style="{th_style} width:14%;">{self.env._('Organization')}</th>
                        <th style="{th_style} width:14%;">{self.env._('Program')}</th>
                        <th style="{th_style} width:14%;">{self.env._('Geo-Location')}</th>
                        <th style="{th_style} width:14%;">{self.env._('Source of Fund')}</th>
                        <th style="{th_style} width:14%;">{self.env._('Project')}</th>
                        <th style="{th_style} width:12%;">{self.env._('Ceiling Type')}</th>
                        <th style="{th_style} width:12%;">{self.env._('Account')}</th>
                        <th style="{th_style} width:9%; text-align:center;">{label_minus_2}</th>
                        <th style="{th_style} width:9%; text-align:center;">{label_minus_1}</th>
                        <th style="{th_style} width:10%; text-align:center;">{label_current}</th>
                        <th style="{th_style} width:10%; text-align:center;">{label_plus_1}</th>
                        <th style="{th_style} width:10%; text-align:center;">{label_plus_2}</th>
                    </tr>

                </thead>

                <tbody>
        """

        def row_fn(rec, depth=0):

            indent = depth * 16

            row = '<tr>'

            segs = [
                "segment1",
                "segment3",
                "segment4",
                "segment5",
                "segment6",
            ]

            first = True

            for seg in segs:

                extra = (
                    f' padding-left:{5 + indent}px;'
                    if first
                    else ''
                )

                row += (
                    f'<td style="{td_style}{extra}">'
                    f'{get_display(rec, seg)}'
                    f'</td>'
                )

                first = False

            row += (
                f'<td style="{td_style}">'
                f'{get_display(rec, "budget_ceiling_type_id")}'
                f'</td>'
            )

            row += (
                f'<td style="{td_style}">'
                f'{get_account_display(rec.account_id)}'
                f'</td>'
            )

            for fy in STATEMENT_AMT_FIELDS:

                row += (
                    f'<td style="{td_num_style}">'
                    f'{fmt(getattr(rec, fy, 0))}'
                    f'</td>'
                )

            row += "</tr>"

            return row

        # Apply current UI Group By / Fold / Domain state.
        col_count = 12

        if o2m_field:
            records, group_fields, fold_nodes = self._get_view_state(
                o2m_field,
                records
            )
        else:
            group_fields = []
            fold_nodes = None

        # Print? selection (None = print everything).
        selected_ids = self._get_print_selected_ids(records)

        if group_fields:

            body = self._render_statement_groups(
                records,
                group_fields,
                fold_nodes,
                row_fn,
                col_count,
                td_style,
                selected_ids=selected_ids,
            )

        else:

            if selected_ids is not None:
                records = records.filtered(
                    lambda r: r.id in selected_ids
                )

            body = ''.join(row_fn(record) for record in records)

        html += body

        html += (
            "</tbody>"
            "</table>"
            "</div>"
        )

        return html

    def _build_additional_details_table(
        self,
        records,
        o2m_field=None
    ):
        """Additional Details PDF table.

        Columns:
            5 segments + Account
            | Requested Amount (FY, FY+1, FY+2)
            | Approved Amount  (FY, FY+1, FY+2)

        Respects UI Domain / Group By / Fold and the Print? selection.
        """

        year = (
            self.fiscal_year_id.date_from.year
            if self.fiscal_year_id and self.fiscal_year_id.date_from
            else False
        )

        year_labels = (
            [str(year), str(year + 1), str(year + 2)]
            if year else [self.env._("FY"), self.env._("FY+1"), self.env._("FY+2")]
        )

        def fmt(value):
            try:
                return self._format_monetary_value(value)
            except Exception:
                return '0.00'

        def get_display(rec, field):
            val = getattr(rec, field, None)
            return (val.sudo().display_name or '') if val else ''

        def get_account_display(account):
            if not account:
                return ''
            acc = account.sudo().with_context(show_parent_account=True)
            code, name = acc.code or '', acc.name or ''
            return f"{code} {name}".strip() if code else name

        th_style = (
            "padding:6px; "
            "border:1px solid #555; "
            "text-align:left; "
            "font-weight:bold;"
        )
        th_center = th_style + " text-align:center;"

        td_style = (
            "padding:5px; "
            "border:1px solid #555; "
            "vertical-align:top;"
        )

        td_num_style = (
            "padding:5px; "
            "border:1px solid #555; "
            "text-align:right; "
            "vertical-align:top;"
        )

        table_style = (
            "width:100%; "
            "border-collapse:collapse; "
            "table-layout:fixed; "
            "border:1px solid #555;"
        )

        text_headers = [
            (self.env._("Organization"), "11%"),
            (self.env._("Program"), "10%"),
            (self.env._("Geo-Location"), "10%"),
            (self.env._("Source of Fund"), "10%"),
            (self.env._("Project"), "10%"),
            (self.env._("Account"), "13%"),
        ]

        head_row1 = ''.join(
            f'<th rowspan="2" style="{th_style} width:{width};">{title}</th>'
            for title, width in text_headers
        )
        head_row1 += (
            f'<th colspan="3" style="{th_center}">{self.env._("Requested Amount")}</th>'
            f'<th colspan="3" style="{th_center}">{self.env._("Approved Amount")}</th>'
        )

        head_row2 = ''.join(
            f'<th style="{th_center} width:6%;">{lbl}</th>'
            for lbl in (year_labels + year_labels)
        )

        html = f"""
        <div style="margin-top:10px;
                    margin-bottom:10px;
                    font-size:11px;">
            {self._get_monetary_format_note_html()}
            <table style="{table_style}">
                <thead style="background:#f0f0f0;">
                    <tr>{head_row1}</tr>
                    <tr>{head_row2}</tr>
                </thead>
                <tbody>
        """

        segs = [
            "segment1",
            "segment3",
            "segment4",
            "segment5",
            "segment6",
        ]

        def row_fn(rec, depth=0):

            indent = depth * 16

            row = '<tr>'

            for i, seg in enumerate(segs):
                extra = f' padding-left:{5 + indent}px;' if i == 0 else ''
                row += (
                    f'<td style="{td_style}{extra}">'
                    f'{get_display(rec, seg)}'
                    f'</td>'
                )

            row += (
                f'<td style="{td_style}">'
                f'{get_account_display(rec.account_id)}'
                f'</td>'
            )

            for f in AD_AMT_FIELDS:
                row += (
                    f'<td style="{td_num_style}">'
                    f'{fmt(getattr(rec, f, 0))}'
                    f'</td>'
                )

            return row + '</tr>'

        col_count = 12

        if o2m_field:
            records, group_fields, fold_nodes = self._get_view_state(
                o2m_field,
                records
            )
        else:
            group_fields, fold_nodes = [], None

        selected_ids = self._get_print_selected_ids(records)

        if group_fields:

            # 6 non-amount columns; first holds the label -> 5 blanks.
            body = self._render_statement_groups(
                records,
                group_fields,
                fold_nodes,
                row_fn,
                col_count,
                td_style,
                selected_ids=selected_ids,
                amt_fields=AD_AMT_FIELDS,
                blank_colspan=5,
            )

        else:

            if selected_ids is not None:
                records = records.filtered(
                    lambda r: r.id in selected_ids
                )

            body = ''.join(row_fn(r) for r in records)

        html += body

        html += (
            "</tbody>"
            "</table>"
            "</div>"
        )

        return html

    def _get_lines_for_placeholder(
        self,
        field_name
    ):
        """Return the records and the exact one2many field used by the
        currently configured Budget Statement type.

        Mapping:
            - Revenue -> revenue_line_ids
            - Normal recurrent/expenditure statements -> expenditure_line_ids
            - State budget statement -> recurrent_expenditure_line_ids
            - State/capital statements -> capital_expenditure_line_ids
            - EBF Revenue -> extra_budgetary_fund_revenue_line_ids
            - EBF Expenditure -> extra_budgetary_fund_line_ids
            - Summary -> summary_line_ids
            - Additional Details -> additional_details_ids
        """

        self.ensure_one()

        menu = self.menu_category or ''

        # Revenue
        if field_name == 'revenue_statement_content':

            if 'revenue_line_ids' in self._fields:
                records = self.revenue_line_ids
                if records:
                    return records, 'revenue_line_ids'

            return False, None

        # Recurrent Expenditure
        if field_name == 'recurrent_expenditure_content':

            if menu == 'state_budget_statement':

                if 'recurrent_expenditure_line_ids' in self._fields:
                    records = self.recurrent_expenditure_line_ids
                    if records:
                        return records, 'recurrent_expenditure_line_ids'

                return False, None

            if 'expenditure_line_ids' in self._fields:
                records = self.expenditure_line_ids
                if records:
                    return records, 'expenditure_line_ids'

            return False, None

        # Capital Expenditure
        if field_name == 'capital_expenditure_content':

            if menu == 'state_budget_statement':

                if 'capital_expenditure_line_ids' in self._fields:
                    records = self.capital_expenditure_line_ids
                    if records:
                        return records, 'capital_expenditure_line_ids'

                return False, None

            if 'expenditure_line_ids' in self._fields:
                records = self.expenditure_line_ids
                if records:
                    return records, 'expenditure_line_ids'

            return False, None

        # EBF Revenue
        if field_name == 'ebf_revenue_content':

            if 'extra_budgetary_fund_revenue_line_ids' in self._fields:
                records = self.extra_budgetary_fund_revenue_line_ids
                if records:
                    return records, 'extra_budgetary_fund_revenue_line_ids'

            return False, None

        # EBF Expenditure
        if field_name == 'extra_budgetary_content':

            if 'extra_budgetary_fund_line_ids' in self._fields:
                records = self.extra_budgetary_fund_line_ids
                if records:
                    return records, 'extra_budgetary_fund_line_ids'

            return False, None

        # Statement Summary
        if field_name == 'statement_summary_content':

            if 'summary_line_ids' in self._fields:
                records = self.summary_line_ids
                if records:
                    return records, 'summary_line_ids'

            return False, None

        # Additional Details
        if field_name == 'additional_details_content':

            if 'additional_details_ids' in self._fields:
                records = self.additional_details_ids
                if records:
                    return records, 'additional_details_ids'

            return False, None

        return False, None

    def action_sync_monetary_format(self, monetary_format):
        """
        Called from statement_print_current_view.js (in the background)
        when the global monetary format dropdown changes, so the hidden
        `monetary_format` field mirrors the user's selection.
        """
        if monetary_format not in MONETARY_FORMAT_DIVISORS:
            return False
        records = self.filtered(lambda r: r.monetary_format != monetary_format)
        if not records:
            return True
        try:
            with self.env.cr.savepoint():
                records.sudo().with_context(tracking_disable=True).write(
                    {'monetary_format': monetary_format}
                )
        except Exception as e:
            # Never block the user (e.g. locked/approved documents);
            # the report still receives the format through the context.
            _logger.warning("Could not sync monetary_format on %s: %s", records, e)
            return False
        return True

    def _get_report_monetary_format(self):
        """Effective format for the PDF: the live dropdown value passed in
        context by the JS, falling back to the synced hidden field."""
        fmt = str(self.env.context.get('monetary_format') or '').lower()
        if fmt not in MONETARY_FORMAT_DIVISORS:
            fmt = self[:1].monetary_format or 'default'
        return fmt

    def _get_monetary_format_note(self):
        """Scale note shown above each statement table. Empty for Default."""
        fmt = self._get_report_monetary_format()
        if fmt == 'k':
            return self.env._("Note: All values are in Thousands.")
        if fmt == 'm':
            return self.env._("Note: All values are in Millions.")
        if fmt == 'b':
            return self.env._("Note: All values are in Billions.")
        return ''

    def _get_monetary_format_note_html(self):
        note = self._get_monetary_format_note()
        if not note:
            return ''
        return (
            f'<div style="text-align:right; font-size:10px; font-style:italic; '
            f'margin-bottom:3px;">{note}</div>'
        )

    def _format_monetary_value(self, val):
        """Format a monetary number per the selected display format.

        Presentation only - the value itself is never changed. Always divides
        by the selected unit (fixed scaling) and adds no K/M/B suffix:
          - default : 11,500,000.00
          - K       : 11,500.00
          - M       : 11.50
        Threshold scaling is intentionally not applied: mixing scaled and
        unscaled numbers would contradict the single scale note.
        """
        fmt = self._get_report_monetary_format()
        val = val or 0.0
        return f"{val / MONETARY_FORMAT_DIVISORS[fmt]['divisor']:,.2f}"

    def _process_dynamic_placeholders(
        self,
        record_object,
        content=None
    ):

        if not self.general_content:
            return ''

        content = content or self.general_content

        def get_field_value(obj, field_path):

            try:

                current = obj.sudo()

                field = None
                last_record = None
                value = None

                for i, part in enumerate(field_path.split('.')):

                    if not hasattr(current, part):
                        return ''

                    if (
                        hasattr(current, '_fields')
                        and part in current._fields
                    ):
                        field = current._fields[part]
                        last_record = current
                        value = getattr(current, part)
                        break

                    current = getattr(current, part)

                    if (
                        hasattr(current, 'sudo')
                        and hasattr(current, '_name')
                    ):
                        current = current.sudo()

                if not field:
                    return ''

                # Binary image field
                if field.type == 'binary' and last_record:
                    # Embed as data URI. A /web/image/... URL makes wkhtmltopdf
                    # download it over HTTP from web.base.url / report.url;
                    # when that isn't reachable from the server it waits ~60s,
                    # then shows a broken image.
                    if not value:
                        return ''
                    try:
                        src = image_data_uri(value)
                    except Exception:
                        return ''
                    return f'<img src="{src}" style="max-height:80px;"/>'

                # Monetary header fields follow the K / M / B format.
                if field.type == 'monetary':
                    return self._format_monetary_value(value)

                # Many2one / relational display name
                if hasattr(value, 'display_name'):
                    return value.display_name or ''

                # List / tuple values
                if isinstance(value, (list, tuple)):
                    return ', '.join([
                        getattr(
                            item,
                            'display_name',
                            getattr(item, 'name', '')
                        )
                        for item in value
                    ])

                return str(value or '')

            except Exception as e:

                _logger.error(
                    f"Error getting field value "
                    f"for {field_path}: {e}"
                )

                return ''

        # <t t-out="object.field">
        content = re.sub(
            r'<t\s+t-out="object\.([^"]+)"\s*>'
            r'.*?</t>',
            lambda m: str(get_field_value(record_object, m.group(1).strip())),
            content,
            flags=re.DOTALL
        )

        # <t t-field="object.field"/>
        content = re.sub(
            r'<t\s+t-field="object\.([^"]+)"\s*/>',
            lambda m: str(get_field_value(record_object, m.group(1).strip())),
            content
        )

        # {{ object.field }}
        content = re.sub(
            r'\{\{\s*object\.([^}]+)\s*\}\}',
            lambda m: str(get_field_value(record_object, m.group(1).strip())),
            content
        )

        return content

    def _process_budget_content(self):
        self.ensure_one()

        content = self.general_content or ""

        for field_name in ALL_CUSTOM_CHAR:

            records, used_o2m = self._get_lines_for_placeholder(field_name)

            # Friendly label from the field definition
            label = (
                self._fields[field_name]._description_string(self.env)
                if field_name in self._fields
                else field_name
            )

            if records:

                if field_name == 'additional_details_content':
                    html = self._build_additional_details_table(
                        records,
                        o2m_field=used_o2m
                    )
                else:
                    html = self._build_statement_table(
                        records,
                        o2m_field=used_o2m
                    )

            else:

                html = (
                    f'<p style="color:#888; '
                    f'font-style:italic;">'
                    f'{self.env._("No data available for %s") % label}'
                    f'</p>'
                )

            for pattern in [

                rf'\{{\{{\s*object\.{field_name}\s*\}}\}}',

                rf'<t[^>]*t-out="object\.{field_name}"'
                rf'[^>]*>.*?</t>',

                rf'<t[^>]*t-out="object\.{field_name}"'
                rf'[^>]*/>',
            ]:

                content = re.sub(
                    pattern,
                    html,
                    content,
                    flags=re.DOTALL
                )

        return self._process_dynamic_placeholders(
            self,
            content=content
        )