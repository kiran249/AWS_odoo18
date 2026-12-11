from odoo import models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'


    # def _prepare_analytic_distribution_line(
    #     self, distribution, account_ids, distribution_on_each_plan
    # ):
    #     vals = super()._prepare_analytic_distribution_line(
    #         distribution, account_ids, distribution_on_each_plan
    #     )

    #     before_budget_approval = False

    #     payment = False
    #     if (
    #         self.move_id.origin_payment_id
    #         and self.move_type == 'entry'
    #     ):
    #         payment = True
        
    
    #     if payment and self.debit > 0:

    #         fiscal_year = self.env['account.fiscal.year'].search([
    #             ('date_from', '<=', self.date),
    #             ('date_to', '>=', self.date),
    #         ], limit=1)

    #         if fiscal_year:
    #             budget_distribution = self.env['budget.budget'].search([
    #                 ('fiscal_year_id', '=', fiscal_year.id),
    #             ], limit=1)

    #             if budget_distribution and budget_distribution.state != 'approved':
    #                 before_budget_approval = True

    #     vals.update({
    #         'before_budget_approval': before_budget_approval,
    #     })

    #     return vals

    def _prepare_analytic_distribution_line(
        self, distribution, account_ids, distribution_on_each_plan
    ):
        vals = super()._prepare_analytic_distribution_line(
            distribution, account_ids, distribution_on_each_plan
        )

        before_budget_approval = False

        accounting_method = self.env.company.accounting_method

        fiscal_year = self.env['account.fiscal.year'].search([
            ('date_from', '<=', self.date),
            ('date_to', '>=', self.date),
        ], limit=1)
        print("---------------------------------fiscal_year", fiscal_year)

        if fiscal_year:
            budget_distribution = self.env['budget.budget'].search([
                ('fiscal_year_id', '=', fiscal_year.id),
            ], limit=1)
            print("---------------------------------budget_distribution", budget_distribution)

            budget_not_approved = (
                budget_distribution
                and budget_distribution.state != 'approved'
            )
            print("---------------------------------budget_not_approved", budget_not_approved)
            print("-----------------------------accounting_method-----",accounting_method)
            print("------------------------------------------self.move_id.move_type",self.move_id.move_type)
            print("------------------------------------------self.debit",self.debit)
            # print("------------------------------------------self.tax_cash_basis_origin_move_id",self.tax_cash_basis_origin_move_id)
            if budget_not_approved:

                if (
                    accounting_method == 'accrual_basis'
                    and self.move_id.move_type == 'in_invoice'
                    and self.debit > 0
                ):
                    before_budget_approval = True

                elif (accounting_method == 'cash_basis'):
                    if self.move_id.tax_cash_basis_origin_move_id and self.move_id.tax_cash_basis_origin_move_id.move_type == 'in_invoice' and self.debit > 0 :
                        before_budget_approval = True

        vals.update({
            'before_budget_approval': before_budget_approval,
        })

        return vals