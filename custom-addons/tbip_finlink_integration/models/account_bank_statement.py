import logging
import time
import uuid

from datetime import datetime, timedelta

import requests

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService


_logger = logging.getLogger(__name__)


class AccountBankStatement(models.Model):
    _inherit = "account.bank.statement"

    finlink_bank_account = fields.Char(
        string="FinLink Bank Account",
        copy=False,
        index=True,
    )

    finlink_statement_date = fields.Date(
        string="FinLink Statement Date",
        copy=False,
        index=True,
    )

    finlink_currency_code = fields.Char(
        string="FinLink Currency Code",
        copy=False,
    )

    finlink_request_reference = fields.Char(
        string="FinLink Request Reference",
        copy=False,
    )

    finlink_response_code = fields.Char(
        string="FinLink Response Code",
        copy=False,
    )

    finlink_response_description = fields.Char(
        string="FinLink Response Description",
        copy=False,
    )

    _sql_constraints = [
        (
            "finlink_statement_unique",
            """
            unique(
                company_id,
                finlink_bank_account,
                finlink_statement_date,
                finlink_currency_code
            )
            """,
            "A FinLink statement already exists for this bank account, date, and currency.",
        ),
    ]


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    finlink_txn_ref = fields.Char(
        string="FinLink Transaction Reference",
        copy=False,
        index=True,
    )

    finlink_line_item = fields.Char(
        string="FinLink Line Item",
        copy=False,
    )

    finlink_bank_date = fields.Date(
        string="FinLink Bank Date",
        copy=False,
    )

    finlink_sign = fields.Selection(
        [
            ("C", "Credit"),
            ("D", "Debit"),
        ],
        string="FinLink Sign",
        copy=False,
    )

    _sql_constraints = [
        (
            "finlink_txn_ref_journal_unique",
            "unique(journal_id, finlink_txn_ref)",
            "This FinLink transaction reference already exists for this journal.",
        ),
    ]

