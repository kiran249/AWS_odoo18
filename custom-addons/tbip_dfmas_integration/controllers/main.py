import json
import time
import uuid

import logging
from odoo import http
from odoo.http import request, Response

from datetime import datetime

_logger = logging.getLogger(__name__)

_logger.warning("DMFAS Controller Loaded")

    

class IFMISInboundController(http.Controller):


    def _create_audit_log(
            self,
            endpoint,
            source_module,
            status_code,
            state,
            request_payload=None,
            response_payload=None,
            error_message=None,
            response_time_ms=0,
            trace_id=None,
            
    ):
        request.env[
            'audit.log.entry'
        ].sudo().create({

            'trace_id': trace_id,

            'api_endpoint': endpoint,

            'http_method': 'post',

            'source_module': source_module,

            'status_code': status_code,
            'state':state,

            'request_ip':
                request.httprequest.remote_addr,

            'token_used':
                request.httprequest.headers.get(
                    'Authorization'
                ),

            'request_payload':
                json.dumps(
                    request_payload,
                    default=str,
                    indent=4
                ) if request_payload else False,

            'response_payload':
                json.dumps(
                    response_payload,
                    default=str,
                    indent=4
                ) if response_payload else False,

            'error_message':
                error_message,

            'response_time_ms':
                response_time_ms,
        })

    def _log_success(
        self,
        endpoint,
        source_module,
        payload,
        response,
        trace_id,
        start_time
    ):

        response_time_ms = (
            time.time() - start_time
        ) * 1000

        self._create_audit_log(
            endpoint=endpoint,
            source_module=source_module,
            status_code=200,
            state='success',
            request_payload=payload,
            response_payload=response,
            response_time_ms=response_time_ms,
            trace_id=trace_id,
        )


    def _log_error(
            self,
            endpoint,
            source_module,
            payload,
            error,
            trace_id,
            start_time
    ):

        response_time_ms = (
            time.time() - start_time
        ) * 1000

        self._create_audit_log(
            endpoint=endpoint,
            source_module=source_module,
            status_code=500,
            state='failed',
            request_payload=payload,
            error_message=str(error),
            response_time_ms=response_time_ms,
            trace_id=trace_id
        )
        request.env.cr.commit()
    # ------------------------------------------------------------------
    # 1. Lender/Granter Master Data
    # ------------------------------------------------------------------

    @http.route(
        '/api/v1/ifmis/dmfas/lenders',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False
    )
    def receive_lenders(self, **kwargs):

        start_time = time.time()

        trace_id = (
            request.httprequest.headers.get(
                'X-Correlation-ID'
            )
            or str(uuid.uuid4())
        )

        # payload = request.get_json_data()
        payload = json.loads(request.httprequest.data.decode('utf-8'))

        try:

            if not payload:

                response = {
                    'status': 'error',
                    'message': 'No payload received'
                }

                self._log_error(
                    endpoint='/api/v1/ifmis/dmfas/lenders',
                    source_module='lender',
                    payload=payload,
                    error=response,
                    trace_id=trace_id,
                    start_time=start_time
                )

                return Response(
                    json.dumps(response),
                    content_type='application/json',
                    status=200
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for lender in payload:

                lender_id = lender.get(
                    'Lender_Granter_ID'
                )

                existing = request.env[
                    'lender.granter.staging'
                ].sudo().search([
                    (
                        'entity_reference_id',
                        '=',
                        lender_id
                    )
                ], limit=1)

                if existing:
                    continue
                timestamp = lender.get('Record_Timestamp')

                if timestamp:
                    timestamp = datetime.strptime(
                        timestamp,
                        '%Y-%m-%dT%H:%M:%SZ'
                    )

                request.env[
                    'lender.granter.staging'
                ].sudo().create({

                    'entity_reference_id':
                        lender.get(
                            'Lender_Granter_ID'
                        ),

                    'legal_name':
                        lender.get(
                            'Legal_Name'
                        ),

                    'partnership_type':
                        lender.get(
                            'Party_Type'
                        ),

                    'relationship_nature':
                        lender.get(
                            'Relationship_Type'
                        ),

                    'country_code':
                        lender.get(
                            'Country_Code'
                        ),

                    'address_line1':
                        lender.get(
                            'Addr_Line1'
                        ),

                    'address_line2':
                        lender.get(
                            'Addr_Line2'
                        ),

                    'city':
                        lender.get(
                            'City'
                        ),

                    'postal_code':
                        lender.get(
                            'Postal_Code'
                        ),

                    'email':
                        lender.get(
                            'E-mail'
                        ),

                    'mobile_number':
                        lender.get(
                            'Mobile_no'
                        ),

                    'telephone':
                        lender.get(
                            'Telephone'
                        ),

                    'fax_number':
                        lender.get(
                            'Fax'
                        ),

                    'website':
                        lender.get(
                            'Website'
                        ),

                    'payment_method':
                        lender.get(
                            'Preferred_Payment_Method'
                        ),

                    'bank_name':
                        lender.get(
                            'Bank_Name'
                        ),

                    'bank_country':
                        lender.get(
                            'Bank_country'
                        ),

                    'bank_swift_code':
                        lender.get(
                            'Bank_SWIFT'
                        ),

                    'bank_account_number':
                        lender.get(
                            'Bank_Account_No'
                        ),

                    'bank_iban_number':
                        lender.get(
                            'Bank_IBAN'
                        ),

                    'account_currency':
                        lender.get(
                            'Account_Currency'
                        ),

                    'intermediate_bank_country':
                        lender.get(
                            'Intermediary_Bank_Country'
                        ),

                    'intermediate_bank':
                        lender.get(
                            'Intermediary_Bank_Name'
                        ),

                    'intermediate_bank_swift_code':
                        lender.get(
                            'Intermediary_Bank_SWIFT'
                        ),

                    'timestamp':
                        timestamp,

                    'state':
                        'draft'
                })

                created_count += 1

            response = {
                'status': 'success',
                'records_created': created_count,
                'trace_id': trace_id
            }

            self._log_success(
                endpoint='/api/v1/ifmis/dmfas/lenders',
                source_module='lender',
                payload=payload,
                response=response,
                trace_id=trace_id,
                start_time=start_time
            )

            return Response(
                    json.dumps(response),
                    content_type='application/json',
                    status=200
                )

        except Exception as e:

            self._log_error(
                endpoint='/api/v1/ifmis/dmfas/lenders',
                source_module='lender',
                payload=payload,
                error=e,
                trace_id=trace_id,
                start_time=start_time
            )

            raise
        

    # ------------------------------------------------------------------
    # 2. Debt Service Schedules
    # ------------------------------------------------------------------
    @http.route(
        '/api/v1/ifmis/dmfas/schedules',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False
    )
    def receive_debt_schedules(self, **kwargs):

        start_time = time.time()

        trace_id = (
            request.httprequest.headers.get(
                'X-Correlation-ID'
            )
            or str(uuid.uuid4())
        )

        #payload = request.get_json_data()
        payload = json.loads(request.httprequest.data.decode('utf-8'))


        try:
            if not payload:
                response = {
                    'status': 'error',
                    'message': 'No payload received'
                }
                self._log_error(
                    endpoint='/api/v1/ifmis/dmfas/schedules',
                    source_module='schedule',
                    payload=payload,
                    error=response,
                    trace_id=trace_id,
                    start_time=start_time
                )

                return Response(
                    json.dumps(response),
                    content_type='application/json',
                    status=200
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for schedule in payload:

                schedule_id = schedule.get('Schedule_ID')

                existing = request.env[
                    'debt.schedule.staging'
                ].sudo().search([
                    ('debt_service_schedule_id', '=', schedule_id)
                ], limit=1)

                if existing:
                    _logger.info(
                        'Duplicate schedule skipped: %s',
                        schedule_id
                    )
                    continue

                record_timestamp = schedule.get('Record_Timestamp')

                if record_timestamp:
                    record_timestamp = datetime.strptime(
                        record_timestamp,
                        '%Y-%m-%dT%H:%M:%SZ'
                    )

                request.env[
                    'debt.schedule.staging'
                ].sudo().create({

                    'debt_service_schedule_id':
                        schedule.get('Schedule_ID'),

                    'loan_reference_number':
                        schedule.get('Contract_ID'),

                    'due_date':
                        schedule.get('Due_Date'),

                    'expected_repayment_date':
                        schedule.get(
                            'Expected_Repayment_Date'
                        ),

                    'currency':
                        schedule.get('Currency'),

                    'due_principal_amount':
                        schedule.get('Due_Principal'),

                    'due_interest_amount':
                        schedule.get('Due_Interest'),

                    'due_penalty_amount':
                        schedule.get('Due_Penalty'),

                    'timestamp':
                        record_timestamp,

                    'state': 'draft'
                })

                created_count += 1

            response = {
                'status': 'success',
                'records_created': created_count,
                'trace_id': trace_id
            }

            self._log_success(
                endpoint='/api/v1/ifmis/dmfas/schedules',
                source_module='schedule',
                payload=payload,
                response=response,
                trace_id=trace_id,
                start_time=start_time
            )

            return Response(
                json.dumps(response),
                content_type='application/json',
                status=200
            )
        
        except Exception as e:

            self._log_error(
                endpoint='/api/v1/ifmis/dmfas/schedules',
                source_module='schedule',
                payload=payload,
                error=e,
                trace_id=trace_id,
                start_time=start_time
            )

            raise
            
    # ------------------------------------------------------------------
    # 3. Disbursement Schedule
    # ------------------------------------------------------------------
    @http.route(
        '/api/v1/ifmis/dmfas/disbursement-schedule',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
    )
    def receive_disbursement_schedule(self, **kwargs):
        start_time = time.time()

        trace_id = (
            request.httprequest.headers.get(
                'X-Correlation-ID'
            )
            or str(uuid.uuid4())
        )

        #payload = request.get_json_data()
        payload = json.loads(request.httprequest.data.decode('utf-8'))
        try:
            if not payload:
                response = {
                    'status': 'error',
                    'message': 'No payload received'
                }
                self._log_error(
                    endpoint='/api/v1/ifmis/dmfas/disbursement-schedule',
                    source_module='disbursement',
                    payload=payload,
                    error=response,
                    trace_id=trace_id,
                    start_time=start_time
                )

                return Response(
                    json.dumps(response),
                    content_type='application/json',
                    status=200
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for disbursement in payload:

                disbursement_id = disbursement.get(
                    'Disbursement_ID'
                )

                existing = request.env[
                    'disbursement.schedule.staging'
                ].sudo().search([
                    ('disbursement_ref_number', '=', disbursement_id)
                ], limit=1)

                if existing:
                    continue
                record_timestamp = disbursement.get('Record_Timestamp')

                if record_timestamp:
                    record_timestamp = datetime.strptime(
                        record_timestamp,
                        '%Y-%m-%dT%H:%M:%SZ'
                    )

                request.env[
                    'disbursement.schedule.staging'
                ].sudo().create({

                    'disbursement_source':
                        disbursement.get('Source_Type'),

                    'source_reference_number':
                        disbursement.get('Source_Ref_No'),

                    'disbursement_ref_number':
                        disbursement.get('Disbursement_ID'),

                    'disbursement_sequence':
                        disbursement.get('Disbursement_Seq'),

                    'disbursement_year':
                        disbursement.get('Disbursement_Year'),

                    'disbursement_month':
                        disbursement.get('Disbursement_Month'),

                    'disbursement_currency':
                        disbursement.get('Currency'),

                    'disbursement_amount':
                        disbursement.get('Amount'),

                    'time_stamp':
                        record_timestamp,

                    'state': 'draft'
                })

                created_count += 1
                
            response = {
                'status': 'success',
                'records_created': created_count,
                'trace_id': trace_id
            }

            self._log_success(
                endpoint='/api/v1/ifmis/dmfas/disbursement-schedule',
                source_module='disbursement',
                payload=payload,
                response=response,
                trace_id=trace_id,
                start_time=start_time
            )

            return Response(
                json.dumps(response),
                content_type='application/json',
                status=200
            )
        except Exception as e:

            self._log_error(
                endpoint='/api/v1/ifmis/dmfas/disbursement-schedule',
                source_module='disbursement',
                payload=payload,
                error=e,
                trace_id=trace_id,
                start_time=start_time
            )

            raise

    # ------------------------------------------------------------------
    # 4. Payment Requests
    # ------------------------------------------------------------------
    @http.route(
        '/api/v1/ifmis/dmfas/payment-requests',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
    )
    def receive_payment_requests(self, **kwargs):

        start_time = time.time()

        trace_id = (
            request.httprequest.headers.get(
                'X-Correlation-ID'
            )
            or str(uuid.uuid4())
        )

        #payload = request.get_json_data()
        payload = json.loads(request.httprequest.data.decode('utf-8'))

        try:

            if not payload:

                response = {
                    'status': 'error',
                    'message': 'No payload received'
                }
                self._log_error(
                    endpoint='/api/v1/ifmis/dmfas/payment-requests',
                    source_module='payment_request',
                    payload=payload,
                    error=response,
                    trace_id=trace_id,
                    start_time=start_time
                )

                return Response(
                    json.dumps(response),
                    content_type='application/json',
                    status=200
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for payment in payload:

                schedule_id = payment.get(
                    'Schedule_ID'
                )

                existing = request.env[
                    'payment.request.staging'
                ].sudo().search([
                    ('debt_service_schedule_id', '=', schedule_id)
                ], limit=1)

                debt_schedule_id = request.env[
                    'debt.schedule.staging'
                ].sudo().search([
                    ('debt_service_schedule_id', '=', schedule_id)
                ], limit=1)

                if existing:
                    continue

                record_timestamp = payment.get('Record_Timestamp')

                if record_timestamp:
                    record_timestamp = datetime.strptime(
                        record_timestamp,
                        '%Y-%m-%dT%H:%M:%SZ'
                    )


                request.env[
                    'payment.request.staging'
                ].sudo().create({

                    'debt_service_schedule_id':
                        payment.get('Schedule_ID'),

                    'loan_reference_number':
                        payment.get('Contract_ID'),

                    'due_date':
                        payment.get('Due_Date'),

                    'lender_name':
                        payment.get('Creditor_Name'),

                    'lender_country':
                        payment.get('Creditor_Country'),

                    'lender_address':
                        payment.get('Creditor_Address'),

                    'lender_bank_name':
                        payment.get('Beneficiary_Bank_Name'),

                    'lender_bank_branch':
                        payment.get('Beneficiary_Branch'),

                    'lender_bank_swift_code':
                        payment.get('Beneficiary_SWIFT'),

                    'lender_bank_account_number':
                        payment.get('Beneficiary_Account_No'),

                    'lender_bank_iban_number':
                        payment.get('Beneficiary_IBAN'),

                    'currency':
                        payment.get('Currency'),

                    'principal_amount':
                        payment.get('Principal_Amount'),

                    'interest_amount':
                        payment.get('Interest_Amount'),

                    'penalty_amount':
                        payment.get('Penalty_Amount'),

                    'total_amount':
                        payment.get('Total_Amount'),

                    'timestamp':
                        record_timestamp,

                    'state': 'draft',
                    'debt_schedule_id':debt_schedule_id.id if debt_schedule_id else False,
                })

                created_count += 1

            response = {
                'status': 'success',
                'records_created': created_count,
                'trace_id': trace_id
            }

            self._log_success(
                endpoint='/api/v1/ifmis/dmfas/payment-requests',
                source_module='payment_request',
                payload=payload,
                response=response,
                trace_id=trace_id,
                start_time=start_time
            )

            return Response(
                    json.dumps(response),
                    content_type='application/json',
                    status=200
                )
        
        except Exception as e:

            self._log_error(
                endpoint='/api/v1/ifmis/dmfas/payment-requests',
                source_module='payment_request',
                payload=payload,
                error=e,
                trace_id=trace_id,
                start_time=start_time
            )

            raise
    # ------------------------------------------------------------------
    # 5. Disbursement Deposit Confirmations
    #    IFMIS → (IFMIS notifies after bank confirms)
    # ------------------------------------------------------------------
    @http.route(
        '/api/v1/ifmis/disbursements/deposit-confirmations',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
    )
    def receive_deposit_confirmations(self, **kwargs):

        start_time = time.time()

        trace_id = (
            request.httprequest.headers.get(
                'X-Correlation-ID'
            )
            or str(uuid.uuid4())
        )

        #payload = request.get_json_data()
        payload = json.loads(request.httprequest.data.decode('utf-8'))

        try:

            if not payload:
                response = {
                    'status': 'error',
                    'message': 'No payload received'
                }
                self._log_error(
                    endpoint='/api/v1/ifmis/disbursements/deposit-confirmations',
                    source_module='deposit_confirmation',
                    payload=payload,
                    error=response,
                    trace_id=trace_id,
                    start_time=start_time
                )

                return Response(
                    json.dumps(response),
                    content_type='application/json',
                    status=200
                )

            if not isinstance(payload, list):
                payload = [payload]

            created_count = 0

            for deposit in payload:

                disbursement_id = deposit.get(
                    'Disbursement_ID'
                )

                existing = request.env[
                    'deposit.notification.staging'
                ].sudo().search([
                    ('disbursement_ref_number', '=', disbursement_id)
                ], limit=1)

                if existing:
                    continue

                record_timestamp = deposit.get('Record_Timestamp')

                if record_timestamp:
                    record_timestamp = datetime.strptime(
                        record_timestamp,
                        '%Y-%m-%dT%H:%M:%SZ'
                    )

                request.env[
                    'deposit.notification.staging'
                ].sudo().create({

                    'disbursement_source':
                        deposit.get('Source_Type'),

                    'source_reference_number':
                        deposit.get('Source_Ref_No'),

                    'disbursement_ref_number':
                        deposit.get('Disbursement_ID'),

                    'disbursement_seq':
                        deposit.get(
                            'disbursement_sequence'
                        ),

                    'deposit_bank_account':
                        deposit.get(
                            'Deposit_Bank_Account'
                        ),

                    'bank_deposit_reference':
                        deposit.get(
                            'Bank_Deposit_Ref'
                        ),

                    'deposit_date':
                        deposit.get('Deposit_Date'),

                    'deposit_currency':
                        deposit.get(
                            'Deposit_Currency'
                        ),

                    'deposit_amount':
                        deposit.get('Deposit_Amount'),

                    'timestamp':
                        record_timestamp,

                    'state': 'draft'
                })

                created_count += 1

            response = {
                'status': 'success',
                'records_created': created_count,
                'trace_id': trace_id
            }

            self._log_success(
                endpoint='/api/v1/ifmis/disbursements/deposit-confirmations',
                source_module='deposit_confirmation',
                payload=payload,
                response=response,
                trace_id=trace_id,
                start_time=start_time
            )

            return Response(
                    json.dumps(response),
                    content_type='application/json',
                    status=200
                )
        
        except Exception as e:

            self._log_error(
                endpoint='/api/v1/ifmis/disbursements/deposit-confirmations',
                source_module='deposit_confirmation',
                payload=payload,
                error=e,
                trace_id=trace_id,
                start_time=start_time
            )

            raise


#class IFMISOutboundController(http.Controller):

    # ------------------------------------------------------------------
    # 6. Payment Execution Confirmations
    # ------------------------------------------------------------------
    #@http.route(
    #    '/api/v1/ifmis/payments/confirmations',
    #    type='http',
    #    auth='none',
      #  methods=['POST'],
       # csrf=False,
    #)
    #def receive_payment_confirmations(self, **kwargs):
     #   _logger.info("IFMIS /payments/confirmations called")

      #  ok, err = _check_auth()
       # if not ok:
        #    return err

        #payload, err = _parse_json_body()
        #if err:
         #   return err

        # This endpoint takes an object with a "confirmations" array
        #if not isinstance(payload, dict) or 'confirmations' not in payload:
         #   return _json_response(
          #      {"status": "error", "code": "400",
           #      "message": "Payload must be a JSON object with a 'confirmations' array"},
            #    status=400
            #)

        #confirmations = payload['confirmations']
        #_logger.info("Received %d payment confirmation(s)", len(confirmations))

        # TODO: persist to model

#        return _json_response({
 #           "status": "success",
  #          "code": "200",
   #         "message": f"{len(confirmations)} payment confirmation(s) received",
    #        "received_count": len(confirmations)
     #   })
    
#