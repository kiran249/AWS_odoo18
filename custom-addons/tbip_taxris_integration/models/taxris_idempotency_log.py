from odoo import fields, models


class TaxrisIdempotencyLog(models.Model):
    """Remembers every Idempotency-Key we've processed, per endpoint, so
    a retried request with the same key returns the original result
    instead of creating a duplicate transaction.
    """

    _name = "taxris.idempotency.log"
    _description = "TaxRIS Integration Idempotency Log"

    idempotency_key = fields.Char(required=True, index=True)
    endpoint = fields.Char(required=True, index=True)
    status_code = fields.Integer(required=True)
    response_json = fields.Text(required=True)
    ifmis_reference = fields.Char()

    request_hash = fields.Char(
        string="Request Hash",
        readonly=True,
        index=True,
        help="SHA-256 of the canonical JSON payload of the first request "
             "that used this Idempotency-Key.",
    )


    _sql_constraints = [
        (
            "key_endpoint_uniq",
            "unique(idempotency_key, endpoint)",
            "This Idempotency-Key was already used for this endpoint.",
        ),
    ]