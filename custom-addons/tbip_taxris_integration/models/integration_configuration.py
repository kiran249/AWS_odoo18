from odoo import fields, models


class IntegrationConfiguration(models.Model):
    
    _inherit = "integration.configuration"

    bill_inquiry_path = fields.Char(
        string="Bill Inquiry Resource Path",
        default="/api/v1/foreign-cash/bill-inquiry",
        help="CONFIRMED (Outbound Consumption Guide Section 3/4). "
             "Full endpoint = base_url + this path.",
    )
    collection_confirmation_path = fields.Char(
        string="Collection Confirmation Resource Path",
        default="/api/v1/foreign-cash/collection-confirmations",
        help="CONFIRMED (Outbound Consumption Guide Section 3/5). "
             "Note the trailing 's' on 'confirmations' - this replaces "
             "the old '/payment' placeholder, which was never correct.",
    )

    # ----------------------------------------------------------------
    # HASH_KEY: DEPRECATED. Per the Outbound Consumption Guide, Section 1:
    # "TaxRIS HASH_KEY is managed inside WSO2 Micro Integrator and is
    # injected before the backend call. IFMIS must not send HASH_KEY in
    # public API requests." Kept only so a previously stored value isn't
    # silently deleted - no longer read by taxris_service.py.
    # ----------------------------------------------------------------
    hash_key_secret = fields.Char(
        string="HASH_KEY Shared Secret (DEPRECATED - do not use)",
        help="DEPRECATED: IFMIS must NOT send HASH_KEY - WSO2 Micro "
             "Integrator injects it internally. No longer referenced "
             "by taxris_service.py.",
    )

    success_result_codes = fields.Char(
        string="TaxRIS Success Result Codes (comma-separated)",
        default="000",
        help="CONFIRMED (Outbound Consumption Guide Section 5.4): "
             "Result.CD '000' means success. Kept as a configurable "
             "allow-list rather than hardcoding '000', in case TaxRIS "
             "later confirms additional success codes.",
    )

    # ----------------------------------------------------------------
    # OAuth2 scopes - CONFIRMED (Outbound Consumption Guide Section 2).
    # Combined together by integration.configuration._get_oauth_scope()
    # on the base model whenever code == 'taxris' - see that method's
    # docstring for how these two fields get used.
    # ----------------------------------------------------------------
    bill_inquiry_scope = fields.Char(
        string="Bill Inquiry OAuth Scope",
        default="taxris.bill.read",
    )
    collection_confirmation_scope = fields.Char(
        string="Collection Confirmation OAuth Scope",
        default="taxris.collection.write",
    )

    asycuda_refund_confirmation_path = fields.Char(
        string="Refund Confirmation Resource Path (ASYCUDA)",
        default="/customs/refund-confirmations",
        help="Indicative path from the Integration Design Document's "
             "'Refund Payment Confirmation Endpoint' section. Confirm "
             "the real path with the ASYCUDA/WSO2 team before go-live - "
             "unlike the TaxRIS paths above, this one is NOT yet "
             "confirmed by an equivalent outbound consumption guide.",
    )