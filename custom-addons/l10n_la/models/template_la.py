# -*- coding: utf-8 -*-
from odoo import models,_
from odoo.addons.account.models.chart_template import template

class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    @template('la')
    def _get_la_template_data(self):
        return {
            'code_digits': '4',
            'property_account_receivable_id': "account_la_1200",
            'property_account_payable_id': "account_la_2000",
            'property_account_expense_categ_id': "account_la_5100",
            'property_account_income_categ_id': "account_la_4100",  
        }

    @template('la', 'res.company')
    def _get_la_res_company(self):
        return {
            self.env.company.id: {
                'anglo_saxon_accounting': True,
                'account_fiscal_country_id': 'base.la',
                'bank_account_code_prefix': '1110',
                'cash_account_code_prefix': '1010',
                'transfer_account_code_prefix': '1100',
                'account_default_pos_receivable_account_id': 'account_la_1200',
                'income_currency_exchange_account_id': 'account_la_4210',
                'expense_currency_exchange_account_id': 'account_la_7100',
                'account_journal_early_pay_discount_loss_account_id': 'account_la_7000',
                'account_journal_early_pay_discount_gain_account_id': 'account_la_4200',
                'account_sale_tax_id': 'tax_vat_10_sale',
                'account_purchase_tax_id': 'tax_vat_10_purchase',
            },
        }
    
    # def _get_chart_template_mapping(self):
    #     mapping = super()._get_chart_template_mapping()
    #     print("33333333333333333333333333333333333333333333333333")
    #     mapping["la"] = {
    #         "name": "Laos",
    #         "country": "base.la",
    #         "currency": "base.LAK",
    #         "code_digits": 4,
    #     }
    #     print("44444444444444444444444444444444444444444444444444",mapping)
    #     return mapping
    
    # def ref(self, xmlid, raise_if_not_found=True):
    #     """
    #     Override ref method to handle Laos localization without parent company issues.
    #     This prevents the system from looking for accounts with parent company prefix.
    #     """
    #     # If this is a Laos account reference and we're loading the 'la' template
    #     if xmlid and xmlid.startswith('account_la_'):
    #         # Try to find it with the l10n_la module prefix first
    #         try:
    #             print("ref", xmlid)
    #             return self.env.ref(f'l10n_la.{xmlid}', raise_if_not_found=False)
    #         except:
    #             pass
        
    #     # Fall back to the original method
    #     return super().ref(xmlid, raise_if_not_found)