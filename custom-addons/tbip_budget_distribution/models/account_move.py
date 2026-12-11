from odoo import api, fields, models, _, Command
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"
    
    
    def _check_budget_for_entry_move(self):
        FiscalYear = self.env['account.fiscal.year']
        moves_for_standard_budget = self.env['account.move']
        for move in self:
            fiscal_year = FiscalYear.search([
                ('date_from', '<=', move.date),
                ('date_to', '>=', move.date),
            ], limit=1)

            if fiscal_year and not fiscal_year.is_budget_approved:
                move._check_advance_budget_for_entry_move(fiscal_year)
            else:
                moves_for_standard_budget |= move

        if moves_for_standard_budget:
            return super(AccountMove,moves_for_standard_budget)._check_budget_for_entry_move()

        return True

    def _check_advance_budget_for_entry_move(self, fiscal_year):
        control_level = self._get_control_level()
        AdvanceBudgetLine = self.env['advance.budget.line']

        line_groups = {}

        
        for line in self.line_ids:
            account = line.account_id

            if not account or account.account_type != 'expense':
                continue

            txn_amount = abs(line.debit - line.credit)

            if not txn_amount:
                continue

            if control_level == 'group':
                key = account.chapter_group_id.id
            elif control_level == 'sub_group':
                key = account.account_chapter_id.id
            else:
                key = account.id

            line_groups.setdefault(key, {
                'lines': [],
                'amount': 0.0,
            })

            line_groups[key]['lines'].append(line)
            line_groups[key]['amount'] += txn_amount

        for key, info in line_groups.items():

            txn_amount_total = info['amount']
            matched_line = False

            advance_lines = AdvanceBudgetLine.search([
                ('advance_budget_id.fiscal_year_id', '=', fiscal_year.id)
            ])

            for abl in advance_lines:

                # Account / control level match
                if control_level == 'group':
                    if (
                        not abl.account_id
                        or abl.account_id.chapter_group_id.id != key
                    ):
                        continue

                elif control_level == 'sub_group':
                    if (
                        not abl.account_id
                        or abl.account_id.account_chapter_id.id != key
                    ):
                        continue

                else:
                    if (
                        not abl.account_id
                        or abl.account_id.id != key
                    ):
                        continue

                # Segment match
                segments_match = True

                for i in range(1, 11):
                    seg_field = f'segment{i}'

                    abl_seg_value = getattr(
                        abl,
                        seg_field,
                        False
                    )

                    move_seg_value = getattr(
                        self,
                        seg_field,
                        False
                    )

                    if abl_seg_value:
                        if (
                            not move_seg_value
                            or move_seg_value.id != abl_seg_value.id
                        ):
                            segments_match = False
                            break
                    else:
                        if move_seg_value:
                            segments_match = False
                            break

                if not segments_match:
                    continue

                if abl.balance < txn_amount_total:

                    difference = (
                        txn_amount_total - abl.balance
                    )

                    raise UserError(
                        "Insufficient Advance Budget : "
                        "Available %.2f, "
                        "Required %.2f, "
                        "Difference %.2f"
                        % (
                            abl.balance,
                            txn_amount_total,
                            difference
                        )
                    )

                matched_line = True
                break

            if not matched_line:
                raise UserError(
                    "No Matching Advance Budget Line found."
                )

        self.show_confirm_button = True
        self.matched_budget = True

        return True
    
    
    
    
    def _check_budget_for_in_invoice_move(self):
        FiscalYear = self.env['account.fiscal.year']
    
        moves_for_standard_budget = self.env['account.move']
    
        for move in self:
    
            if move.invoice_origin:
                moves_for_standard_budget |= move
                continue
    
            fiscal_year = FiscalYear.search([
                ('date_from', '<=', move.date),
                ('date_to', '>=', move.date),
            ], limit=1)
    
            if fiscal_year and not fiscal_year.is_budget_approved:
                move._check_advance_budget_for_in_invoice_move(fiscal_year)
            else:
                moves_for_standard_budget |= move
    
        if moves_for_standard_budget:
            return super(AccountMove,moves_for_standard_budget)._check_budget_for_in_invoice_move()
    
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Success",
                "message": "Budget Availability is successful!",
                "type": "success",
            }
        }
        
    def _check_advance_budget_for_in_invoice_move(self, fiscal_year):
        control_level = self._get_control_level()
        AdvanceBudgetLine = self.env['advance.budget.line']
    
        line_groups = {}
    
        for line in self.invoice_line_ids:
    
            account = getattr(line, 'real_account_id', False)
    
            if not account or account.account_type not in ['expense']:
                continue
    
            txn_amount = abs(getattr(line, 'price_total', 0.0))
    
            if not txn_amount:
                continue
    
            if control_level == 'group':
                key = account.chapter_group_id.id
            elif control_level == 'sub_group':
                key = account.account_chapter_id.id
            else:
                key = account.id
    
            line_groups.setdefault(key, {
                'lines': [],
                'amount': 0.0,
            })
    
            line_groups[key]['lines'].append(line)
            line_groups[key]['amount'] += txn_amount
    
        for key, info in line_groups.items():
    
            txn_amount_total = info['amount']
            matched_line = False
    
            advance_lines = AdvanceBudgetLine.search([
                ('advance_budget_id.fiscal_year_id', '=', fiscal_year.id)
            ])
    
            for abl in advance_lines:
    
                # Account / control level match
                if control_level == 'group':
                    if (
                        not abl.account_id
                        or abl.account_id.chapter_group_id.id != key
                    ):
                        continue
    
                elif control_level == 'sub_group':
                    if (
                        not abl.account_id
                        or abl.account_id.account_chapter_id.id != key
                    ):
                        continue
    
                else:
                    if (
                        not abl.account_id
                        or abl.account_id.id != key
                    ):
                        continue
    
                # Segment match
                segments_match = True
    
                for i in range(1, 11):
                    seg_field = f'segment{i}'
    
                    abl_seg_value = getattr(
                        abl,
                        seg_field,
                        False
                    )
    
                    move_seg_value = getattr(
                        self,
                        seg_field,
                        False
                    )
    
                    if abl_seg_value:
                        if (
                            not move_seg_value
                            or move_seg_value.id != abl_seg_value.id
                        ):
                            segments_match = False
                            break
                    else:
                        if move_seg_value:
                            segments_match = False
                            break
    
                if not segments_match:
                    continue
    
                if abl.balance < txn_amount_total:
    
                    difference = (
                        txn_amount_total - abl.balance
                    )
    
                    raise UserError(
                        "Insufficient Advance Budget : "
                        "Available %.2f, Required %.2f, Difference %.2f"
                        % (
                            abl.balance,
                            txn_amount_total,
                            difference
                        )
                    )
    
                matched_line = True
                break
    
            if not matched_line:
    
                problem_lines = info['lines']
                products = []
    
                for l in problem_lines:
                    if l.product_id:
                        products.append(
                            l.product_id.display_name
                        )
                    else:
                        products.append(
                            l.name or "No Product"
                        )
    
                raise UserError(
                    "No matching Advance Budget line found for product(s):\n- "
                    + "\n- ".join(set(products))
                )
    
        self.show_confirm_button = True
        self.matched_budget = True
    
        return True
        
    
    
    
    
    
    
    
    
    