from odoo import api, fields, models, _
from odoo.exceptions import UserError
import logging
import requests

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = "account.move"

    # =========================================================
    # FINLINK SMARTCASH FIELDS
    # =========================================================

    finlink_smartcash_instruction_no = fields.Char(string="SmartCash Instruction No",copy=False,readonly=True,)

    finlink_smartcash_status = fields.Char(string="SmartCash Status",copy=False,readonly=True,)

    finlink_smartcash_response_code = fields.Char(string="SmartCash Response Code",copy=False,readonly=True,)

    finlink_smartcash_response_message = fields.Char(string="SmartCash Response Message",copy=False,readonly=True,)

    finlink_smartcash_transaction_date = fields.Datetime(string="SmartCash Transaction Date",copy=False,readonly=True,)

    finlink_smartcash_total_rows = fields.Integer(string="SmartCash Total Rows",copy=False,readonly=True,)

    finlink_smartcash_total_row_success = fields.Integer(string="SmartCash Successful Rows",copy=False,readonly=True,)


    # =========================================================
    # PREPARE ONE SMARTCASH ITEM
    # =========================================================

    def _prepare_smartcash_item_payload(self):
        self.ensure_one()

        return {
            "id": str(self.id),
            "batchno": self.finlink_smartcash_instruction_no or "",
            "nodoc": self.name or "",
            "dteaprv": (self.date.strftime("%Y-%m-%d") if self.date else ""),
            "ccurr": self.currency_id.name or "LAK",
            "kamt": f"{self.amount_total:.2f}",
            "famt": f"{self.amount_total:.2f}",

            # =================================================
            # TODO:
            # Replace these values with your actual Odoo fields.
            # =================================================
            "ctreas": "109",
            "cdistr": "00",
            "bnkacct": "",
            "bnknme": "",
            "tin": "",
            "tpepay": "TS",
            "refno": "",
            "dtepayed": "",
        }

    # =========================================================
    # SEND SMARTCASH BATCH TO FINLINK
    # =========================================================

    def action_send_smartcash_to_finlink(self):

        moves = self

        if not moves:
            raise UserError(_("Please select at least one SmartCash record."))

        # =====================================================
        # CHECK THAT RECORDS ARE SMARTCASH
        # =====================================================

        invalid_moves = moves.filtered(lambda move: move.journal_payment_type != "contra")

        if invalid_moves:
            raise UserError(_("Only SmartCash records can be sent to FinLink."))

        # =====================================================
        # CHECK STATE
        # =====================================================

        unposted_moves = moves.filtered(lambda move: move.state != "posted")

        if unposted_moves:
            raise UserError(_(
                "Only posted SmartCash records can be sent to FinLink.\n\n"
                "Unposted records:\n%s"
            ) % "\n".join(unposted_moves.mapped("name")))

        # =====================================================
        # CHECK DATE
        # =====================================================

        dates = moves.mapped("date")

        if len(set(dates)) > 1:
            raise UserError(_(
                "All SmartCash records in one batch must have "
                "the same date."
            ))

        # =====================================================
        # CHECK CURRENCY
        # =====================================================

        currencies = moves.mapped("currency_id")

        if len(currencies) > 1:
            raise UserError(_(
                "All SmartCash records in one batch must use "
                "the same currency."
            ))

        # =====================================================
        # GET FINLINK CONFIGURATION
        # =====================================================

        config = self.env["integration.configuration"].search([("code", "=", "finlink"),("active", "=", True),], limit=1)

        if not config:
            raise UserError(_(
                "No active FinLink integration configuration "
                "was found."
            ))

        # =====================================================
        # GET ACCESS TOKEN
        # =====================================================

        access_token = config.get_access_token()

        if not access_token:
            raise UserError(_("Unable to get FinLink access token."))

        # =====================================================
        # GENERATE SMARTCASH BATCH NUMBER
        # =====================================================

        instruction_no = self.env["ir.sequence"].next_by_code("finlink.smartcash")

        if not instruction_no:
            raise UserError(_("SmartCash batch sequence is not configured."))

        # =====================================================
        # SAVE BATCH INFORMATION
        # =====================================================

        moves.write({
            "finlink_smartcash_instruction_no": instruction_no,
            "finlink_smartcash_status": "Sending",
            "finlink_smartcash_total_rows": len(moves),
            "finlink_smartcash_total_row_success": 0,
            "finlink_smartcash_response_code": False,
            "finlink_smartcash_response_message": False,
            "finlink_smartcash_transaction_date": False,
        })

        # =====================================================
        # PREPARE ITEMS
        # =====================================================

        items = []

        for move in moves:
            items.append(move._prepare_smartcash_item_payload())

        # =====================================================
        # CALCULATE TOTAL
        # =====================================================

        batch_total = sum(moves.mapped("amount_total"))

        batch_total = f"{batch_total:.2f}"

        # =====================================================
        # PREPARE BATCH PAYLOAD
        # =====================================================

        payload = {
            "transaction_type": "SmartCash",
            "instruct_no": instruction_no,
            "total_amount": batch_total,
            "total_row": str(len(moves)),
            "date": (
                dates[0].strftime("%Y-%m-%d")
                if dates
                else fields.Date.context_today(self).strftime(
                    "%Y-%m-%d"
                )
            ),
            "data": items,
        }

        # =====================================================
        # FINLINK SMARTCASH URL
        # =====================================================

        #url = (config.base_url.rstrip("/")+ "/smartcash")

        if not config.smartcash_transaction_path:
            raise UserError(_("SmartCash transaction path is not configured in the FinLink integration configuration."))

        url = config.base_url.rstrip("/") + "/" + config.smartcash_transaction_path.lstrip("/")

        # =====================================================
        # HEADERS
        # =====================================================

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Access-token": access_token,
        }

        # =====================================================
        # LOG REQUEST
        # =====================================================

        _logger.info(
            "Sending SmartCash batch to FinLink."
        )

        _logger.info(
            "SmartCash Batch Instruction No: %s",
            instruction_no,
        )

        _logger.info(
            "SmartCash Payment Orders: %s",
            moves.mapped("name"),
        )

        _logger.info(
            "SmartCash Payload: %s",
            payload,
        )

        # =====================================================
        # SEND REQUEST
        # =====================================================

        try:

            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=config.timeout_seconds or 30,
                verify=False,
            )

            _logger.info(
                "FinLink SmartCash HTTP status: %s",
                response.status_code,
            )

            _logger.info(
                "FinLink SmartCash response: %s",
                response.text,
            )

        # =====================================================
        # TIMEOUT
        # =====================================================

        except requests.exceptions.ConnectTimeout:

            moves.write({
                "finlink_smartcash_status": "Failed",
                "finlink_smartcash_response_message":
                    "Connection timeout",
            })

            raise UserError(_(
                "Connection timeout while contacting "
                "FinLink SmartCash."
            ))

        # =====================================================
        # CONNECTION ERROR
        # =====================================================

        except requests.exceptions.ConnectionError as e:

            moves.write({
                "finlink_smartcash_status": "Failed",
                "finlink_smartcash_response_message": str(e),
            })

            raise UserError(_(
                "Could not connect to FinLink SmartCash.\n\n%s"
            ) % e)

        # =====================================================
        # OTHER REQUEST ERROR
        # =====================================================

        except requests.exceptions.RequestException as e:

            moves.write({
                "finlink_smartcash_status": "Failed",
                "finlink_smartcash_response_message": str(e),
            })

            raise UserError(_(
                "FinLink SmartCash request failed.\n\n%s"
            ) % e)

        # =====================================================
        # PARSE RESPONSE
        # =====================================================

        try:

            result = response.json()

        except ValueError:

            moves.write({
                "finlink_smartcash_status": "Failed",
                "finlink_smartcash_response_message":
                    response.text,
            })

            raise UserError(_(
                "FinLink returned an invalid JSON response.\n\n%s"
            ) % response.text)

        # =====================================================
        # HTTP ERROR
        # =====================================================

        if response.status_code >= 400:

            message = result.get("message") or (
                "FinLink rejected the SmartCash batch."
            )

            moves.write({
                "finlink_smartcash_status": "Failed",
                "finlink_smartcash_response_message": message,
            })

            raise UserError(_(
                "FinLink rejected the SmartCash batch.\n\n"
                "Message: %s"
            ) % message)

        # =====================================================
        # GET BATCH SUCCESS COUNT
        # =====================================================

        total_row_success = int(
            result.get("total_row_success") or 0
        )

        moves.write({
            "finlink_smartcash_total_row_success":
                total_row_success,
        })

        # =====================================================
        # GET RESPONSE ITEMS
        # =====================================================

        response_items = result.get("data") or []

        # =====================================================
        # IMPORTANT:
        #
        # SmartCash response does not contain the item "id".
        #
        # Therefore we map response items by their position.
        #
        # Request:
        # data[0] -> Move 1
        # data[1] -> Move 2
        #
        # Response:
        # data[0] -> Move 1
        # data[1] -> Move 2
        #
        # This assumes FinLink preserves item order.
        # =====================================================

        success_count = 0
        failure_count = 0

        for index, move in enumerate(moves):

            # =================================================
            # NO RESPONSE FOR THIS ITEM
            # =================================================

            if index >= len(response_items):

                move.write({
                    "finlink_smartcash_status": "Failed",
                    "finlink_smartcash_response_code": False,
                    "finlink_smartcash_response_message":
                        "No item-level response received "
                        "from FinLink.",
                })

                failure_count += 1

                continue

            # =================================================
            # GET ITEM RESPONSE
            # =================================================

            item_result = response_items[index]

            code = item_result.get("code")

            message = item_result.get("message")

            transaction_date = item_result.get(
                "transaction_date"
            )

            # =================================================
            # SUCCESS
            #
            # FinLink specification:
            # 114 = Success
            # =================================================

            if str(code) == "114":

                vals = {
                    "finlink_smartcash_status": message or "Success",

                    "finlink_smartcash_response_code":
                        str(code),

                    "finlink_smartcash_response_message":
                        message or "Success",
                }

                if transaction_date:

                    vals[
                        "finlink_smartcash_transaction_date"
                    ] = fields.Datetime.to_datetime(
                        transaction_date
                    )

                move.write(vals)

                success_count += 1

            # =================================================
            # FAILURE
            # =================================================

            else:

                move.write({
                    "finlink_smartcash_status": "Failed",

                    "finlink_smartcash_response_code":
                        str(code) if code else False,

                    "finlink_smartcash_response_message":
                        message or "SmartCash item failed.",
                })

                failure_count += 1

        # =====================================================
        # FINAL NOTIFICATION
        # =====================================================

        if failure_count:

            notification_type = "warning"

            message = _(
                "SmartCash batch completed.\n"
                "Successful: %s\n"
                "Failed: %s\n"
                "Batch: %s"
            ) % (
                success_count,
                failure_count,
                instruction_no,
            )

        else:

            notification_type = "success"

            message = _(
                "SmartCash batch sent successfully.\n"
                "Successful: %s\n"
                "Batch: %s"
            ) % (
                success_count,
                instruction_no,
            )

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("FinLink SmartCash"),
                "message": message,
                "type": notification_type,
                "sticky": False,
            }
        }