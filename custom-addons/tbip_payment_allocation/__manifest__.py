# -*- encoding: utf-8 -*-
##############################################################################
#
#  OpenERP, Open Source Management Solution
#  Copyright (C) 2024 ZestyBeanz Technologies Pvt Ltd(<http://www.zbeanztech.com>)
#  This program is free software: you can redistribute it and/or modify
#  it under the terms of the GNU Affero General Public License as
#  published by the Free Software Foundation, either version 3 of the
#  License, or (at your option) any later version.
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU Affero General Public License for more details.
#  You should have received a copy of the GNU Affero General Public License
#  along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################
{
    "name": "ImpactPRO Payment Allocation",
    "version": "18.0.0.36",
    "summary": "Allocation of partner payments to invoices",
    "description": """ This module allows allocation of
    customer and supplier payments against
    their respective invoices, improving
    reconciliation and financial control.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "module_type": "official",
    "depends": [
        "account",
        "tbip_base",
        "tbip_accounting_method",
    ],
    'images': "tbip_payment_allocation/static/description/icon.png",
    "data": [
        "security/ir.model.access.csv",
        "reports/report_payment_receipt.xml",
        "wizard/match_invoices_wiz_view.xml",
        "views/account_payment_view.xml",
        "views/res_partner_view.xml",
        "views/account_move_view.xml",
        "views/account_account_view.xml",
    ],
    "license": "LGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}
