import json
import time
import uuid
import logging

from datetime import datetime

from odoo import http
from odoo.http import request, Response

from odoo.addons.tbip_integration.services.audit_service import ApiAuditService


_logger = logging.getLogger(__name__)

_logger.warning("DMFAS Controller Loaded")


class IFMISInboundController(http.Controller):

    # ==================================================================
    # COMMON AUDIT START
    # ==================================================================

    def _start_audit(self,api_name,endpoint,payload,trace_id,start_time,):
        """
        Create the common audit.log record.

        """

        headers = dict(request.httprequest.headers)

        idempotency_key = headers.get("Idempotency-Key")

        audit_log = ApiAuditService.start(
            request.env,
            integration="dmfas",
            direction="inbound",
            api_name=api_name,
            endpoint=endpoint,
            http_method="POST",
            request_headers=headers,
            request_payload=payload,
            trace_id=trace_id,
            idempotency_key=idempotency_key,
            request_ip=request.httprequest.remote_addr,
        )

        return audit_log

    # ==================================================================
    # COMMON AUDIT SUCCESS
    # ==================================================================

    def _audit_success(self,audit_log,start_time,response,):
        """
        Complete the common audit log for a successful API call.
        """
        ApiAuditService.complete(audit_log,start_time,200,response,)

    # ==================================================================
    # COMMON AUDIT ERROR
    # ==================================================================

    def _audit_error(self,audit_log,start_time,status_code,response=None,error_message=None,):
        """
        Complete the common audit log for a failed API call.
        """
        ApiAuditService.complete(audit_log,start_time,status_code,response or {},error_message=error_message,)


    # ==================================================================
    # 1. LENDER / GRANTER MASTER DATA
    # ==================================================================

    @http.route(
        "/api/v1/ifmis/dmfas/lenders",
        type="http",
        auth="jwt_ifmis",
        methods=["POST"],
        csrf=False,
    )
    def receive_lenders(self, **kwargs):

        start_time = time.perf_counter()

        trace_id = (
            request.httprequest.headers.get("X-Correlation-ID")
            or request.httprequest.headers.get("Correlation-ID")
            or str(uuid.uuid4())
        )

        # --------------------------------------------------------------
        # Read JSON payload safely
        # --------------------------------------------------------------

        payload = None

        try:

            payload = json.loads(request.httprequest.data.decode("utf-8"))

        except (ValueError, UnicodeDecodeError) as e:
            audit_log = self._start_audit(
                api_name="DMFAS Lender / Granter",
                endpoint="/api/v1/ifmis/dmfas/lenders",
                payload=None,
                trace_id=trace_id,
                start_time=start_time,
            )

            response = {
                "status": "error",
                "message": "Invalid JSON body",
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,400,response,str(e),)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=400,
            )

        # --------------------------------------------------------------
        # START AUDIT
        # --------------------------------------------------------------

        audit_log = self._start_audit(
            api_name="DMFAS Lender / Granter",
            endpoint="/api/v1/ifmis/dmfas/lenders",
            payload=payload,
            trace_id=trace_id,
            start_time=start_time,
        )

        try:

            # ----------------------------------------------------------
            # Empty payload
            # ----------------------------------------------------------

            if not payload:

                response = {
                    "status": "error",
                    "message": "No payload received",
                    "trace_id": trace_id,
                }

                self._audit_error(audit_log,start_time,400,response,response["message"],)

                return Response(
                    json.dumps(response),
                    content_type="application/json",
                    status=400,
                )

            # ----------------------------------------------------------
            # Make sure payload is a list
            # ----------------------------------------------------------

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            # ----------------------------------------------------------
            # Process lenders
            # ----------------------------------------------------------

            for lender in payload:

                currency_rec = False

                curreny_id = lender.get("Currency")
                if curreny_id:
                    currency_rec = (request.env["res.currency"].sudo().search([("name","=",str(curreny_id).strip(),)],limit=1,))

                timestamp = lender.get("Record_Timestamp")

                if timestamp:
                    timestamp = datetime.strptime(timestamp,"%Y-%m-%dT%H:%M:%SZ",)

                required_fields = {
                    "Lender_Granter_ID": lender.get("Lender_Granter_ID"),
                    "Legal_Name": lender.get("Legal_Name"),}

                missing_fields = [
                    field_name
                    for field_name, value
                    in required_fields.items()
                    if not value
                ]

                if missing_fields:

                    message = ("Missing required field(s): %s"% ", ".join(missing_fields))

                    response = {
                        "status": "error",
                        "message": message,
                        "trace_id": trace_id,
                    }

                    self._audit_error(audit_log,start_time,400,response,message,)

                    return Response(
                        json.dumps(response),
                        content_type="application/json",
                        status=400,
                    )

                lender_id = lender.get("Lender_Granter_ID")

                existing = (request.env["debt.commitment.lender.granter"].sudo().search([("entity_reference_id","=",lender_id,)],limit=1,))

                vals = {
                    "entity_reference_id": lender.get("Lender_Granter_ID"),
                    "legal_name": lender.get("Legal_Name"),
                    "partnership_type": lender.get("Party_Type"),
                    "relationship_nature": lender.get("Relationship_Type"),
                    "country_code": lender.get("Country_Code"),
                    "address_line1": lender.get("Addr_Line1"),
                    "address_line2": lender.get("Addr_Line2"),
                    "city": lender.get("City"),
                    "postal_code": lender.get("Postal_Code"),
                    "email": lender.get("E-mail"),
                    "mobile_number": lender.get("Mobile_no"),
                    "telephone": lender.get("Telephone"),
                    "fax_number": lender.get("Fax"),
                    "website": lender.get("Website"),
                    "payment_method": lender.get("Preferred_Payment_Method"),
                    "bank_name": lender.get("Bank_Name"),
                    "bank_country": lender.get("Bank_country"),
                    "bank_swift_code": lender.get("Bank_SWIFT"),
                    "bank_account_number": lender.get("Bank_Account_No"),
                    "bank_iban_number": lender.get("Bank_IBAN"),
                    "account_currency": lender.get("Account_Currency"),
                    "currency_id": (currency_rec.id if currency_rec else False),
                    "intermediate_bank_country": lender.get("Intermediary_Bank_Country"),
                    "intermediate_bank": lender.get("Intermediary_Bank_Name"),
                    "intermediate_bank_swift_code": lender.get("Intermediary_Bank_SWIFT"),
                }

                if existing:
                    existing.write(vals)

                    response = {
                        "status": "success",
                        "message": "Duplicate - Skipped",
                        "trace_id": trace_id,
                    }

                    # We do NOT complete the audit here because
                    # this is one batch request. The final response
                    # will complete the audit once.

                    continue

                vals["state"] = "draft"

                request.env["debt.commitment.lender.granter"].sudo().create(vals)

                created_count += 1

            # ----------------------------------------------------------
            # Final response
            # ----------------------------------------------------------

            response = {
                "status": "success",
                "records_created": created_count,
                "trace_id": trace_id,
            }

            self._audit_success(audit_log,start_time,response,)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=200,
            )

        except Exception as e:

            _logger.exception("Error processing DMFAS lender request")

            response = {
                "status": "error",
                "message": str(e),
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,500,response,str(e),)

            raise

    # ==================================================================
    # 2. DEBT SERVICE SCHEDULES
    # ==================================================================

    @http.route(
        "/api/v1/ifmis/dmfas/schedules",
        type="http",
        auth="jwt_ifmis",
        methods=["POST"],
        csrf=False,
    )
    def receive_debt_schedules(self, **kwargs):

        start_time = time.perf_counter()

        trace_id = (
            request.httprequest.headers.get("X-Correlation-ID")
            or request.httprequest.headers.get("Correlation-ID")
            or str(uuid.uuid4())
        )

        payload = None

        try:

            payload = json.loads(request.httprequest.data.decode("utf-8"))

        except (ValueError, UnicodeDecodeError) as e:

            audit_log = self._start_audit(
                api_name="DMFAS Debt Service Schedule",
                endpoint="/api/v1/ifmis/dmfas/schedules",
                payload=None,
                trace_id=trace_id,
                start_time=start_time,
            )

            response = {
                "status": "error",
                "message": "Invalid JSON body",
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,400,response,str(e),)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=400,
            )

        audit_log = self._start_audit(
            api_name="DMFAS Debt Service Schedule",
            endpoint="/api/v1/ifmis/dmfas/schedules",
            payload=payload,
            trace_id=trace_id,
            start_time=start_time,
        )

        try:

            if not payload:

                response = {
                    "status": "error",
                    "message": "No payload received",
                    "trace_id": trace_id,
                }

                self._audit_error(audit_log,start_time,400,response,response["message"],)

                return Response(
                    json.dumps(response),
                    content_type="application/json",
                    status=400,
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for schedule in payload:

                schedule_id = schedule.get("Schedule_ID")

                existing = (request.env["debt.commitment.schedule"].sudo().search([("debt_service_schedule_id","=",schedule_id,)],limit=1,))

                if existing:
                    _logger.info("Duplicate schedule skipped: %s",schedule_id,)
                    continue

                currency_rec = False

                curreny_id = schedule.get("Currency")

                if curreny_id:

                    currency_rec = (request.env["res.currency"].sudo().search([("name","=",str(curreny_id).strip(),)],limit=1,))

                record_timestamp = schedule.get("Record_Timestamp")

                if record_timestamp:

                    record_timestamp = datetime.strptime(record_timestamp,"%Y-%m-%dT%H:%M:%SZ",)

                request.env["debt.commitment.schedule"].sudo().create(
                    {
                        "debt_service_schedule_id": schedule.get("Schedule_ID"),
                        "loan_reference_number": schedule.get("Contract_ID"),
                        "due_date": schedule.get("Due_Date"),
                        "expected_repayment_date": schedule.get("Expected_Repayment_Date"),
                        "currency": schedule.get("Currency"),
                        "due_principal_amount": schedule.get("Due_Principal"),
                        "due_interest_amount": schedule.get("Due_Interest"),
                        "due_penalty_amount": schedule.get("Due_Penalty"),
                        "state": "draft",
                        "currency_id": (currency_rec.id if currency_rec else False),
                    }
                )

                created_count += 1

            response = {
                "status": "success",
                "records_created": created_count,
                "trace_id": trace_id,
            }

            self._audit_success(audit_log,start_time,response,)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=200,
            )

        except Exception as e:

            _logger.exception("Error processing DMFAS schedule request")

            response = {
                "status": "error",
                "message": str(e),
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,500,response,str(e),)

            raise

    # ==================================================================
    # 3. DISBURSEMENT SCHEDULE
    # ==================================================================

    @http.route(
        "/api/v1/ifmis/dmfas/disbursement-schedule",
        type="http",
        auth="jwt_ifmis",
        methods=["POST"],
        csrf=False,
    )
    def receive_disbursement_schedule(self, **kwargs):

        start_time = time.perf_counter()

        trace_id = (
            request.httprequest.headers.get("X-Correlation-ID")
            or request.httprequest.headers.get("Correlation-ID")
            or str(uuid.uuid4())
        )

        payload = None

        try:

            payload = json.loads(request.httprequest.data.decode("utf-8"))

        except (ValueError, UnicodeDecodeError) as e:

            audit_log = self._start_audit(
                api_name="DMFAS Disbursement Schedule",
                endpoint="/api/v1/ifmis/dmfas/disbursement-schedule",
                payload=None,
                trace_id=trace_id,
                start_time=start_time,
            )

            response = {
                "status": "error",
                "message": "Invalid JSON body",
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,400,response,str(e),)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=400,
            )

        audit_log = self._start_audit(
            api_name="DMFAS Disbursement Schedule",
            endpoint="/api/v1/ifmis/dmfas/disbursement-schedule",
            payload=payload,
            trace_id=trace_id,
            start_time=start_time,
        )

        try:

            if not payload:

                response = {
                    "status": "error",
                    "message": "No payload received",
                    "trace_id": trace_id,
                }

                self._audit_error(audit_log,start_time,400,response,response["message"],)

                return Response(
                    json.dumps(response),
                    content_type="application/json",
                    status=400,
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for disbursement in payload:

                disbursement_id = disbursement.get("Disbursement_ID")

                existing = (request.env["debt.commitment.disbursement.schedule"].sudo().search([("disbursement_ref_number","=",disbursement_id,)],limit=1,))

                if existing:
                    continue

                record_timestamp = disbursement.get("Record_Timestamp")

                if record_timestamp:
                    record_timestamp = datetime.strptime(record_timestamp,"%Y-%m-%dT%H:%M:%SZ",)

                currency_rec = False

                curreny_id = disbursement.get("Currency")

                if curreny_id:
                    currency_rec = (request.env["res.currency"].sudo().search([("name","=",str(curreny_id).strip(),)],limit=1,))

                request.env["debt.commitment.disbursement.schedule"].sudo().create(
                    {
                        "disbursement_source": disbursement.get("Source_Type"),
                        "source_reference_number": disbursement.get("Source_Ref_No"),
                        "disbursement_ref_number": disbursement.get("Disbursement_ID"),
                        "disbursement_sequence": disbursement.get("Disbursement_Seq"),
                        "disbursement_year": disbursement.get("Disbursement_Year"),
                        "disbursement_month": disbursement.get("Disbursement_Month"),
                        "disbursement_currency": disbursement.get("Currency"),
                        "currency_id": (currency_rec.id if currency_rec else False),
                        "disbursement_amount": disbursement.get("Amount"),
                        "state": "draft",
                    }
                )

                created_count += 1

            response = {
                "status": "success",
                "records_created": created_count,
                "trace_id": trace_id,
            }

            self._audit_success(audit_log,start_time,response,)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=200,
            )

        except Exception as e:

            _logger.exception("Error processing DMFAS disbursement schedule")

            response = {
                "status": "error",
                "message": str(e),
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,500,response,str(e),)

            raise

    # ==================================================================
    # 4. PAYMENT REQUESTS
    # ==================================================================

    @http.route(
        "/api/v1/ifmis/dmfas/payment-requests",
        type="http",
        auth="jwt_ifmis",
        methods=["POST"],
        csrf=False,
    )
    def receive_payment_requests(self, **kwargs):

        start_time = time.perf_counter()

        trace_id = (
            request.httprequest.headers.get("X-Correlation-ID")
            or request.httprequest.headers.get("Correlation-ID")
            or str(uuid.uuid4())
        )

        payload = None

        try:

            payload = json.loads(request.httprequest.data.decode("utf-8"))

        except (ValueError, UnicodeDecodeError) as e:

            audit_log = self._start_audit(
                api_name="DMFAS Payment Request",
                endpoint="/api/v1/ifmis/dmfas/payment-requests",
                payload=None,
                trace_id=trace_id,
                start_time=start_time,
            )

            response = {
                "status": "error",
                "message": "Invalid JSON body",
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,400,response,str(e),)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=400,
            )

        audit_log = self._start_audit(
            api_name="DMFAS Payment Request",
            endpoint="/api/v1/ifmis/dmfas/payment-requests",
            payload=payload,
            trace_id=trace_id,
            start_time=start_time,
        )

        try:

            if not payload:

                response = {
                    "status": "error",
                    "message": "No payload received",
                    "trace_id": trace_id,
                }

                self._audit_error(audit_log,start_time,400,response,response["message"],)

                return Response(
                    json.dumps(response),
                    content_type="application/json",
                    status=400,
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for payment in payload:

                schedule_id = payment.get("Schedule_ID")

                existing = (request.env["debt.commitment.payment.request"].sudo().search([("debt_service_schedule_id","=",schedule_id,)],limit=1,))

                debt_schedule_id = (request.env["debt.commitment.schedule"].sudo().search([("debt_service_schedule_id","=",schedule_id,)],limit=1,))

                if existing:
                    continue

                currency_rec = False

                curreny_id = payment.get("Currency")

                if curreny_id:

                    currency_rec = (
                        request.env["res.currency"].sudo().search([("name","=",str(curreny_id).strip(),)],limit=1,))

                record_timestamp = payment.get("Record_Timestamp")

                if record_timestamp:
                    record_timestamp = datetime.strptime(record_timestamp,"%Y-%m-%dT%H:%M:%SZ",)

                request.env["debt.commitment.payment.request"].sudo().create(
                    {
                        "debt_service_schedule_id": payment.get("Schedule_ID"),
                        "loan_reference_number": payment.get("Contract_ID"),
                        "due_date": payment.get("Due_Date"),
                        "lender_name": payment.get("Creditor_Name"),
                        "lender_country": payment.get("Creditor_Country"),
                        "lender_address": payment.get("Creditor_Address"),
                        "lender_bank_name": payment.get("Beneficiary_Bank_Name"),
                        "lender_bank_branch": payment.get("Beneficiary_Branch"),
                        "lender_bank_swift_code": payment.get("Beneficiary_SWIFT"),
                        "lender_bank_account_number": payment.get("Beneficiary_Account_No"),
                        "lender_bank_iban_number": payment.get("Beneficiary_IBAN"),
                        "currency": payment.get("Currency"),
                        "currency_id": (currency_rec.id if currency_rec else False),
                        "principal_amount": payment.get("Principal_Amount"),
                        "interest_amount": payment.get("Interest_Amount"),
                        "penalty_amount": payment.get("Penalty_Amount"),
                        "total_amount": payment.get("Total_Amount"),
                        "state": "draft",
                        "debt_schedule_id": (debt_schedule_id.id if debt_schedule_id else False),
                    }
                )

                created_count += 1

            response = {
                "status": "success",
                "records_created": created_count,
                "trace_id": trace_id,
            }

            self._audit_success(audit_log,start_time,response,)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=200,
            )

        except Exception as e:

            _logger.exception("Error processing DMFAS payment request")

            response = {
                "status": "error",
                "message": str(e),
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,500,response,str(e),)

            raise

    # ==================================================================
    # 5. DISBURSEMENT DEPOSIT CONFIRMATIONS
    # ==================================================================

    @http.route(
        "/api/v1/ifmis/disbursements/deposit-confirmations",
        type="http",
        auth="jwt_ifmis",
        methods=["POST"],
        csrf=False,
    )
    def receive_deposit_confirmations(self, **kwargs):

        start_time = time.perf_counter()

        trace_id = (
            request.httprequest.headers.get("X-Correlation-ID")
            or request.httprequest.headers.get("Correlation-ID")
            or str(uuid.uuid4())
        )

        payload = None

        try:

            payload = json.loads(request.httprequest.data.decode("utf-8"))

        except (ValueError, UnicodeDecodeError) as e:

            audit_log = self._start_audit(
                api_name="DMFAS Deposit Confirmation",
                endpoint="/api/v1/ifmis/disbursements/deposit-confirmations",
                payload=None,
                trace_id=trace_id,
                start_time=start_time,
            )

            response = {
                "status": "error",
                "message": "Invalid JSON body",
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,400,response,str(e),)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=400,
            )

        audit_log = self._start_audit(
            api_name="DMFAS Deposit Confirmation",
            endpoint="/api/v1/ifmis/disbursements/deposit-confirmations",
            payload=payload,
            trace_id=trace_id,
            start_time=start_time,
        )

        try:

            if not payload:

                response = {
                    "status": "error",
                    "message": "No payload received",
                    "trace_id": trace_id,
                }

                self._audit_error(audit_log,start_time,400,response,response["message"],)

                return Response(
                    json.dumps(response),
                    content_type="application/json",
                    status=400,
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for deposit in payload:

                disbursement_id = deposit.get("Disbursement_ID")

                existing = (request.env["debt.commitment.deposit.notification"].sudo().search([("disbursement_ref_number","=",disbursement_id,)],limit=1,))

                if existing:
                    continue

                record_timestamp = deposit.get("Record_Timestamp")

                if record_timestamp:
                    record_timestamp = datetime.strptime(record_timestamp,"%Y-%m-%dT%H:%M:%SZ",)

                request.env["debt.commitment.deposit.notification"].sudo().create(
                    {
                        "disbursement_source": deposit.get("Source_Type"),
                        "source_reference_number": deposit.get("Source_Ref_No"),
                        "disbursement_ref_number": deposit.get("Disbursement_ID"),
                        "disbursement_seq": deposit.get("disbursement_sequence"),
                        "deposit_bank_account": deposit.get("Deposit_Bank_Account"),
                        "bank_deposit_reference": deposit.get("Bank_Deposit_Ref"),
                        "deposit_date": deposit.get("Deposit_Date"),
                        "deposit_currency": deposit.get("Deposit_Currency"),
                        "deposit_amount": deposit.get("Deposit_Amount"),
                        "state": "draft",
                    }
                )

                created_count += 1

            response = {
                "status": "success",
                "records_created": created_count,
                "trace_id": trace_id,
            }

            self._audit_success(audit_log,start_time,response,)

            return Response(
                json.dumps(response),
                content_type="application/json",
                status=200,
            )

        except Exception as e:

            _logger.exception("Error processing DMFAS deposit confirmation")

            response = {
                "status": "error",
                "message": str(e),
                "trace_id": trace_id,
            }

            self._audit_error(audit_log,start_time,500,response,str(e),)

            raise