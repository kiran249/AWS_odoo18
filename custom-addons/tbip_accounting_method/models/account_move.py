from odoo import api, fields, models, _, Command
from odoo.exceptions import UserError

class AccountMove(models.Model):
    _inherit = "account.move"


    # show_confirm_button = fields.Boolean(default=False, copy=False)

    # @api.model_create_multi
    # def create(self, vals_list):
    #     moves = super().create(vals_list)
    #
    #     for move in moves:
    #         print("1111111111111111111111111111111111111111",move)
    #         if move.move_type in ('in_invoice', 'in_refund','out_invoice', 'out_refund') and move.invoice_origin:
    #             move._origin.line_ids._compute_account_id()
    #     return moves
    
    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)

        for move in moves:
            if move.move_type in ('in_invoice', 'in_refund','out_invoice', 'out_refund') and move.invoice_origin:
                move.line_ids.filtered(lambda l: l.display_type != 'tax')._compute_account_id()
        return moves
    
    
    
    
        
    

    

    def _collect_tax_cash_basis_values(self):
            ''' Collect all information needed to create the tax cash basis journal entries:
            - Determine if a tax cash basis journal entry is needed.
            - Compute the lines to be processed and the amounts needed to compute a percentage.
            :return: A dictionary:
                * move:                     The current account.move record passed as parameter.
                * to_process_lines:         A tuple (caba_treatment, line) where:
                                                - caba_treatment is either 'tax', 'base', or 'regular' depending on what should
                                                be considered on the line when generating the caba entry.
                                                'regular' is for lines without any tax treatment.
                                                - line is an account.move.line record being not exigible on the tax report.
                * currency:                 The currency on which the percentage has been computed.
                * total_balance:            sum(payment_term_lines.mapped('balance').
                * total_residual:           sum(payment_term_lines.mapped('amount_residual').
                * total_amount_currency:    sum(payment_term_lines.mapped('amount_currency').
                * total_residual_currency:  sum(payment_term_lines.mapped('amount_residual_currency').
                * is_fully_paid:            A flag indicating the current move is now fully paid.
            '''
            self.ensure_one()

            values = {
                'move': self,
                'to_process_lines': [],
                'total_balance': 0.0,
                'total_residual': 0.0,
                'total_amount_currency': 0.0,
                'total_residual_currency': 0.0,
            }

            currencies = set()
            has_term_lines = False
            has_caba_lines = False 
            
            for line in self.line_ids:
                if line.account_type in ('asset_receivable', 'liability_payable'):
                    sign = 1 if line.balance > 0.0 else -1

                    currencies.add(line.currency_id)
                    has_term_lines = True
                    values['total_balance'] += sign * line.balance
                    values['total_residual'] += sign * line.amount_residual
                    values['total_amount_currency'] += sign * line.amount_currency
                    values['total_residual_currency'] += sign * line.amount_residual_currency

                elif line.tax_line_id.tax_exigibility == 'on_payment':
                    values['to_process_lines'].append(('tax', line))
                    currencies.add(line.currency_id)
                    has_caba_lines = True

                elif 'on_payment' in line.tax_ids.flatten_taxes_hierarchy().mapped('tax_exigibility'):
                    values['to_process_lines'].append(('base', line))
                    currencies.add(line.currency_id)
                    has_caba_lines = True
                
                elif line.account_type in ('expense', 'income', 'expense_depreciation', 'expense_direct_cost') and not line.tax_line_id and not line.tax_ids:
                    # Regular expense/income line without any taxes
                    # Include for cash basis accounting
                    values['to_process_lines'].append(('regular', line))
                    currencies.add(line.currency_id)

            if not values['to_process_lines'] or not has_term_lines:
                return None

            if len(currencies) == 1:
                values['currency'] = list(currencies)[0]
            else:
                return None

            values['is_fully_paid'] = self.company_id.currency_id.is_zero(values['total_residual']) \
                                    or values['currency'].is_zero(values['total_residual_currency'])

            return values
        
        
    # def action_post(self):
    #     print("-------action_post------ ")
    #     for move in self:
    #         move._check_period_open(move.date)
    #         move.action_check_budget_availability()
    #
    #     return super().action_post()
            
    
    # def action_check_budget_availability(self):
    #     """Entry point - called from action_post()."""
    #     company = self.env.company
    #     enable_budget_control = bool(company.enable_budget_control)
    #     print("=======enable_budget_control=======", enable_budget_control)
    #
    #     if not enable_budget_control:
    #         self.matched_budget = True
    #         return True
    #
    #     exempted_orgs = company.exempted_org.ids
    #
    #     for move in self:
    #
    #         override_group = self.env.ref("tbip_budget_control.group_override_budget_check")
    #         if override_group in self.env.user.groups_id:
    #             if move.override_budget_check:
    #                 move.matched_budget = True
    #                 continue
    #
    #         if move.segment1:
    #             is_child = self.env['account.analytic.account'].search_count([
    #                 ('id', 'child_of', exempted_orgs),
    #                 ('id', '=', move.segment1.id)
    #             ]) > 0
    #
    #             if is_child:
    #                 move.matched_budget = True
    #                 continue
    #
    #         if move.move_type == 'entry':
    #             result=move._check_budget_for_entry_move()
    #             if isinstance(result, dict):   
    #                 return result
    #         elif move.move_type == 'in_invoice':
    #            result= move._check_budget_for_in_invoice_move()
    #            if isinstance(result, dict):   
    #                return result
    #         else:
    #             move.matched_budget = True
    #
    #     return True


    # # ============================================================
    # # JOURNAL ENTRY BUDGET CHECK
    # # ============================================================
    #
    # def _check_budget_for_entry_move(self):
    #     """Budget validation for Journal Entries."""
    #     control_level = self._get_control_level()
    #     BudgetLine = self.env['budget.lines']
    #
    #     for move in self:
    #         entry_date = move.date
    #         lines = move.line_ids
    #         all_lines_matched = True
    #         line_groups = {}
    #
    #         # Aggregate lines by control level
    #         for line in lines:
    #             account = getattr(line, 'account_id', False)
    #             if not account or account.account_type not in ['expense']:
    #                 continue
    #
    #             txn_amount = abs(line.debit - line.credit)
    #             if txn_amount == 0:
    #                 continue
    #             if control_level == 'group':
    #                 key = account.chapter_group_id.id
    #             elif control_level == 'sub_group':
    #                 key = account.account_chapter_id.id
    #             else:
    #                 key = account.id
    #
    #             line_groups.setdefault(key, {'lines': [], 'amount': 0.0})
    #             line_groups[key]['lines'].append(line)
    #             line_groups[key]['amount'] += txn_amount
    #         # Validate against budget
    #         for key, info in line_groups.items():
    #             txn_amount_total = info['amount']
    #             matched_line = False
    #
    #             domain = [
    #                 ('date_from', '<=', entry_date),
    #                 ('date_to', '>=', entry_date),
    #             ]
    #             budget_lines = BudgetLine.search(domain)
    #
    #             for bl in budget_lines:
    #                 # Control level match
    #                 if control_level == 'group':
    #                     match_control = bl.account_chapter_id and key == bl.account_chapter_id.id
    #                 elif control_level == 'sub_group':
    #                     match_control = bl.account_sub_chapter_id and key == bl.account_sub_chapter_id.id
    #                 else:
    #                     match_control = bl.account_id and key == bl.account_id.id
    #
    #                 if not match_control:
    #                     continue
    #
    #                 # Segment match
    #                 segments_match = True
    #                 for i in range(1, 11):
    #                     seg_field = f'segment{i}'
    #                     bl_seg_value = getattr(bl, seg_field, False)
    #                     move_seg_value = getattr(move, seg_field, False)
    #                     if bl_seg_value:
    #                         if not move_seg_value or move_seg_value.id != bl_seg_value.id:
    #                             segments_match = False
    #                             break
    #                     else:
    #                         if move_seg_value:
    #                             segments_match = False
    #                             break
    #                 if not segments_match:
    #                     continue
    #
    #                 # Budget balance check
    #                 if bl.balance < txn_amount_total:
    #                     difference = txn_amount_total - bl.balance
    #                     raise UserError("Insufficient Budget : Available %.2f, Required %.2f, Difference %.2f" % (bl.balance, txn_amount_total,difference))
    #
    #                 matched_line = True
    #                 break
    #             if not matched_line:
    #                 raise UserError("No matching budget line found.")
    #         move.show_confirm_button = True
    #         if all_lines_matched:
    #             move.matched_budget = True
    #
    #
    # # ============================================================
    # # VENDOR BILL (INVOICE) BUDGET CHECK
    # # ============================================================
    #
    # def _check_budget_for_in_invoice_move(self):
    #     """Budget validation for Vendor Bills."""
    #     control_level = self._get_control_level()
    #     BudgetLine = self.env['budget.lines']
    #
    #     for move in self:
    #         if move.invoice_origin:
    #             print("🔸 Skipping budget check (linked to PO):", move.invoice_origin)
    #             continue
    #         entry_date = move.date
    #         lines = move.invoice_line_ids
    #         all_lines_matched = True
    #         line_groups = {}
    #
    #         # Aggregate lines by control level
    #         for line in lines:
    #             account = getattr(line, 'real_account_id', False)
    #             if not account or account.account_type not in ['expense']:
    #                 continue
    #
    #             txn_amount = abs(getattr(line, 'price_total', 0.0))
    #             if txn_amount == 0:
    #                 continue
    #
    #             if control_level == 'group':
    #                 key = account.chapter_group_id.id
    #             elif control_level == 'sub_group':
    #                 key = account.account_chapter_id.id
    #             else:
    #                 key = account.id
    #
    #             line_groups.setdefault(key, {'lines': [], 'amount': 0.0})
    #             line_groups[key]['lines'].append(line)
    #             line_groups[key]['amount'] += txn_amount
    #
    #         # Validate against budget
    #         for key, info in line_groups.items():
    #             txn_amount_total = info['amount']
    #             matched_line = False
    #
    #             domain = [
    #                 ('date_from', '<=', entry_date),
    #                 ('date_to', '>=', entry_date),
    #             ]
    #             budget_lines = BudgetLine.search(domain)
    #
    #             for bl in budget_lines:
    #                 # Control level match
    #                 if control_level == 'group':
    #                     match_control = bl.account_chapter_id and key == bl.account_chapter_id.id
    #                 elif control_level == 'sub_group':
    #                     match_control = bl.account_sub_chapter_id and key == bl.account_sub_chapter_id.id
    #                 else:
    #                     match_control = bl.account_id and key == bl.account_id.id
    #
    #                 if not match_control:
    #                     continue
    #
    #                 # Segment match
    #                 segments_match = True
    #                 for i in range(1, 11):
    #                     seg_field = f'segment{i}'
    #                     bl_seg_value = getattr(bl, seg_field, False)
    #                     move_seg_value = getattr(move, seg_field, False)
    #                     if bl_seg_value:
    #                         if not move_seg_value or move_seg_value.id != bl_seg_value.id:
    #                             segments_match = False
    #                             break
    #                     else:
    #                         if move_seg_value:
    #                             segments_match = False
    #                             break
    #
    #                 if not segments_match:
    #                     continue
    #
    #                 # Budget balance check
    #                 if bl.balance < txn_amount_total:
    #                     difference = txn_amount_total - bl.balance
    #                     raise UserError("Insufficient Budget : Available %.2f, Required %.2f, Difference %.2f" % (bl.balance, txn_amount_total,difference))
    #
    #                 matched_line = True
    #                 break
    #             # if not matched_line:
    #             #     raise UserError("No matching Budget found.")
    #             if not matched_line:
    #                 problem_lines = info['lines']
    #                 products = []
    #
    #                 for l in problem_lines:
    #                     if l.product_id:
    #                         products.append(l.product_id.display_name)
    #                     else:
    #                         products.append(l.name or "No Product")
    #
    #                 raise UserError(
    #                     "No matching budget line found for product(s):\n- " +
    #                     "\n- ".join(set(products))
    #                 )
    #
    #         move.show_confirm_button = True
    #         if all_lines_matched:
    #             move.matched_budget = True
    #
    #     return {
    #             "type": "ir.actions.client",
    #             "tag": "display_notification",
    #             "params": {
    #                 "title": "Success",
    #                 "message": "Budget Availability is successful!",
    #                 "type": "success",
    #             }
    #         }


    