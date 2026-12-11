from odoo import api, fields, models, _, Command
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)

# Budget line field matched against the account key, per control level.
# Anything not listed here (i.e. account level) matches on 'account_id'.
CONTROL_LEVEL_FIELD = {
    'group': 'account_chapter_id',
    'sub_group': 'account_sub_chapter_id',
}


class AccountMove(models.Model):
    _inherit = "account.move"
    
    
    
    matched_budget=fields.Boolean(string="Matched Budget")
    
    override_budget_check = fields.Boolean(
        string="Override Budget Check",
        help="If enabled, skips the budget checking process.",
        
    )
    show_confirm_button = fields.Boolean(default=False, copy=False)
    
    
    def button_cancel(self):
        res = super(AccountMove, self).button_cancel()
        self.write({'matched_budget': False})
        return res
    
    def action_check_budget(self):
        return self.action_check_budget_availability()
    
    
    
    def action_post(self):
        for move in self:
            move.action_check_budget_availability()
        return super().action_post()
    
    
    def action_check_budget_availability(self):
        """Entry point - called from action_post()."""
        company = self.env.company
        enable_budget_control = bool(company.enable_budget_control)

        if not enable_budget_control:
            self.matched_budget = True
            return True
        
        exempted_orgs = company.exempted_org.ids

        for move in self:

            override_group = self.env.ref("tbip_budget_control.group_override_budget_check")
            if override_group in self.env.user.groups_id:
                if move.override_budget_check:
                    move.matched_budget = True
                    continue

            if move.segment1:
                is_child = self.env['account.analytic.account'].search_count([
                    ('id', 'child_of', exempted_orgs),
                    ('id', '=', move.segment1.id)
                ]) > 0

                if is_child:
                    move.matched_budget = True
                    continue

            if move.move_type == 'entry':
                result=move._check_budget_for_entry_move()
                if isinstance(result, dict):   
                    return result
            elif move.move_type == 'in_invoice':
               result= move._check_budget_for_in_invoice_move()
               if isinstance(result, dict):   
                   return result
            else:
                move.matched_budget = True

        return True
    
    
    
    # ============================================================
    # ACCOUNT & ORGANIZATION HIERARCHY HELPER
    # ============================================================

    def _get_record_chain(self, record):
        """Return [record.id, parent.id, ..., root.id], walking the parent
        field to the top. Guards against cycles."""
        if not record:
            return []
        parent_name = record._parent_name or 'parent_id'
        if parent_name not in record._fields:
            return [record.id]

        chain, seen = [], set()
        current = record
        while current and current.id not in seen:
            seen.add(current.id)
            chain.append(current.id)
            current = current[parent_name]
        return chain

    def _get_account_hierarchy_ids(self, account, levels=None):
        """Return [account.id, parent.id, ...] up to the top account.
        levels=None means no limit."""
        if not account:
            return []
        chain = self._get_record_chain(account.with_context(show_parent_account=True))
        if levels is not None:
            chain = chain[:levels + 1]
        return chain

    def _split_segment1(self, analytic_ids):
        """Split analytic ids into (segment1 record, other ids),
        identifying segment1 by its analytic plan."""
        Analytic = self.env['account.analytic.account'].sudo()
        if not analytic_ids:
            return Analytic, frozenset()

        analytics = Analytic.browse(list(analytic_ids)).exists()
        segment1 = analytics.filtered(
            lambda a: a.plan_id.segments == 'segment1'
            or getattr(a, 'root_plan_id', a.plan_id).segments == 'segment1'
        )[:1]

        other_ids = frozenset(analytic_ids)
        if segment1:
            other_ids -= {segment1.id}
        return segment1, other_ids

    def _index_budget_lines(self, budget_lines, field_name):
        """Group budget lines by (field value id, frozenset of segment ids)."""
        index = {}
        empty = self.env['budget.lines']
        for bl in budget_lines:
            value = bl[field_name]
            if not value:
                continue
            segment_ids = frozenset(
                bl[f"segment{i}"].id for i in range(1, 11) if bl[f"segment{i}"]
            )
            key = (value.id, segment_ids)
            index[key] = index.get(key, empty) | bl
        return index

    def _get_budget_index_for_move(self, move, control_level):
        budget_lines = self.env['budget.lines'].search([
            ('date_from', '<=', move.date),
            ('date_to', '>=', move.date),
            ('budget_id.state', '=', 'approved')
        ])
        field_name = CONTROL_LEVEL_FIELD.get(control_level, 'account_id')
        return self._index_budget_lines(budget_lines, field_name)

    def _find_matching_budget_lines(self, index, control_level, account, account_key, analytic_ids):
        """Climb org (segment1) as the outer loop and account as the inner
        loop; segments 2-10 must match exactly. First match wins.
        At group / sub_group level only the org climbs."""
        segment1, other_ids = self._split_segment1(analytic_ids)
        org_chain = self._get_record_chain(segment1) if segment1 else [False]

        if control_level in CONTROL_LEVEL_FIELD:
            account_chain = [account_key] if account_key else []
        else:
            account_chain = self._get_account_hierarchy_ids(account)

        for org_id in org_chain:
            target_segments = (other_ids | {org_id}) if org_id else other_ids
            for account_id in account_chain:
                lines = index.get((account_id, target_segments))
                if lines:
                    if org_id != (segment1.id or False) or account_id != account_chain[0]:
                        _logger.debug(
                            "Budget fallback match: org %s -> %s, account %s -> %s",
                            segment1.id, org_id, account_chain[0], account_id,
                        )
                    return lines, org_id, account_id

        return self.env['budget.lines'], False, False


    def _match_budget_lines(self, budget_lines, field_name, value, analytic_ids):
        """Filter budget_lines whose `field_name` matches `value` (account_id,
        account_chapter_id, or account_sub_chapter_id) AND whose segment set
        exactly matches analytic_ids."""
        matched = self.env['budget.lines']
        for bl in budget_lines:
            bl_value = getattr(bl, field_name, False)
            if not bl_value or bl_value.id != value:
                continue

            budget_segment_ids = {
                getattr(bl, f"segment{i}").id
                for i in range(1, 11)
                if getattr(bl, f"segment{i}", False)
            }

            if budget_segment_ids != analytic_ids:
                continue

            matched |= bl

        return matched


    # ============================================================
    # JOURNAL ENTRY BUDGET CHECK
    # ============================================================

    def _check_budget_for_entry_move(self):
        """Budget validation for Journal Entries."""
        control_level = self._get_control_level()

        for move in self:
            lines = move.line_ids
            line_groups = {}

            # Aggregate lines by control level
            for line in lines:
                account = line.account_id
                if not account or account.account_type != 'expense':
                    continue

                txn_amount = abs(line.debit - line.credit)
                if not txn_amount:
                    continue

                if control_level == 'group':
                    account_key = account.chapter_group_id.id
                elif control_level == 'sub_group':
                    account_key = account.account_chapter_id.id
                else:
                    account_key = account.id

                analytic_distribution = line.analytic_distribution or {}

                analytic_ids = []
                for key, percentage in analytic_distribution.items():
                    if not percentage:
                        continue
                    for analytic_id in str(key).split(','):
                        analytic_id = analytic_id.strip()
                        if analytic_id:
                            analytic_ids.append(int(analytic_id))

                analytic_key = tuple(sorted(set(analytic_ids)))

                key = (account_key, analytic_key)

                line_groups.setdefault(key, {
                    'lines': [],
                    'amount': 0.0,
                    'account': account,
                })

                line_groups[key]['lines'].append(line)
                line_groups[key]['amount'] += txn_amount

            if not line_groups:
                move.matched_budget = True
                move.show_confirm_button = True
                continue

            budget_index = self._get_budget_index_for_move(move, control_level)

            # Validate against budget
            for (account_key, analytic_key), info in line_groups.items():
                txn_amount_total = info['amount']
                account = info['account']

                matching_budget_lines, _org_id, _account_id = self._find_matching_budget_lines(
                    budget_index, control_level, account, account_key, set(analytic_key)
                )

                if not matching_budget_lines:
                    raise UserError(_("No matching budget line found."))

                total_balance = sum(
                    matching_budget_lines.mapped('balance')
                )

                if total_balance < txn_amount_total:
                    difference = txn_amount_total - total_balance

                    raise UserError(
                        "Insufficient Budget : Available %.2f, Required %.2f, Difference %.2f"
                        % (
                            total_balance,
                            txn_amount_total,
                            difference,
                        )
                    )


            move.matched_budget = True
            move.show_confirm_button = True


    # ============================================================
    # VENDOR BILL (INVOICE) BUDGET CHECK
    # ============================================================

    def _check_budget_for_in_invoice_move(self):
        """Budget validation for Vendor Bills."""
        control_level = self._get_control_level()

        for move in self:
            if move.invoice_origin:
                continue
            lines = move.invoice_line_ids
            line_groups = {}

            for line in lines:
                account = getattr(line, 'real_account_id', False)
                if not account or account.account_type != 'expense':
                    continue

                txn_amount = abs(line.price_total)
                if not txn_amount:
                    continue

                if control_level == 'group':
                    account_key = account.chapter_group_id.id
                elif control_level == 'sub_group':
                    account_key = account.account_chapter_id.id
                else:
                    account_key = account.id

                analytic_distribution = line.analytic_distribution or {}

                analytic_key = tuple(sorted({
                    int(a.strip())
                    for key, percentage in analytic_distribution.items()
                    if percentage
                    for a in str(key).split(',')
                    if a.strip()
                }))
                key = (account_key, analytic_key)

                line_groups.setdefault(key, {
                    'lines': [],
                    'amount': 0.0,
                    'account': account,
                })

                line_groups[key]['lines'].append(line)
                line_groups[key]['amount'] += txn_amount

            budget_index = (
                self._get_budget_index_for_move(move, control_level) if line_groups else {}
            )

            # Validate against budget
            for key, info in line_groups.items():
                account_key, analytic_key = key
                txn_amount_total = info['amount']
                account = info['account']

                matching_budget_lines, _org_id, _account_id = self._find_matching_budget_lines(
                    budget_index, control_level, account, account_key, set(analytic_key)
                )

                if not matching_budget_lines:
                    problem_lines = info['lines']
                    products = []

                    for l in problem_lines:
                        if l.product_id:
                            products.append(l.product_id.display_name)
                        else:
                            products.append(l.name or "No Product")

                    raise UserError(
                        "No matching budget line found for product(s):\n- "
                        + "\n- ".join(set(products))
                    )

                total_balance = sum(
                    matching_budget_lines.mapped('balance')
                )
                if move.currency_id != move.company_id.currency_id:
                    total_balance = move.company_id.currency_id._convert(
                        total_balance,
                        move.currency_id,
                        move.company_id,
                        move.invoice_date,
                    )
                currency = move.currency_id
                if total_balance < txn_amount_total:
                    difference = txn_amount_total - total_balance

                    raise UserError(_(
                        "Insufficient Budget:\n"
                        "Available: %s %.2f\n"
                        "Required: %s %.2f\n"
                        "Difference: %s %.2f"
                    ) % (
                        currency.symbol,
                        total_balance,
                        currency.symbol,
                        txn_amount_total,
                        currency.symbol,
                        difference,
                    ))


            move.matched_budget = True
            move.show_confirm_button = True

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Success",
                "message": "Budget Availability is successful!",
                "type": "success",
            }
        }
    
    
    # ============================================================
    # CONTROL LEVEL ACCESSOR
    # ============================================================

    def _get_control_level(self):
        """Return the control level defined on the move's company."""
        self.ensure_one()
        company = self.company_id or self.env.company
        return company.control_level

    
    