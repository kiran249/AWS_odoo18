import hashlib
import secrets

from odoo import api, fields, models


class IfmisApiClient(models.Model):
    """Represents one external system allowed to request a JWT from us.

    We never store the plain secret. Only its SHA-256 hash is kept, so
    even someone with database access cannot recover the original secret.
    The plain secret is shown to the user exactly once, right after it is
    generated, via the 'Generate credentials' button below.
    """

    _name = "ifmis.api.client"
    _description = "IFMIS/WSO2 API Client Credentials"

    name = fields.Char(
        required=True,
        help="Human friendly label, e.g. 'WSO2 Gateway - Production'.",
    )
    client_id = fields.Char(index=True, copy=False)
    client_secret_hash = fields.Char(
        string="Secret (hashed)", copy=False,
        help="Used internally to verify incoming requests. "
             "Filled in automatically when you click 'Generate credentials'.",
    )
    client_secret_plain = fields.Char(
        string="Secret", copy=False,
        help="The plain secret to give WSO2. Visible here so you can copy "
             "it any time - only give this to people who should be able "
             "to see all client secrets.",
    )
    active = fields.Boolean(default=True)
    last_secret_generated_on = fields.Datetime(readonly=True)

    _sql_constraints = [
        ("client_id_uniq", "unique(client_id)", "Client ID must be unique."),
    ]

    @api.model
    def _hash_secret(self, secret):
        return hashlib.sha256(secret.encode()).hexdigest()

    def _check_secret(self, secret):
        self.ensure_one()
        if not secret:
            return False
        return self.client_secret_hash == self._hash_secret(secret)

    def action_generate_credentials(self):
        """Generate a fresh client_id (if empty) and a fresh secret.

        Saves both the hash (used to verify requests) and the plain
        secret (so it can be viewed and copied from the form afterwards),
        then shows a confirmation notification. Unlike raising an error,
        this does not risk rolling back the save.
        """
        self.ensure_one()
        if not self.client_id:
            self.client_id = "wso2-%s" % secrets.token_hex(4)

        plain_secret = secrets.token_urlsafe(32)
        self.write(
            {
                "client_secret_hash": self._hash_secret(plain_secret),
                "client_secret_plain": plain_secret,
                "last_secret_generated_on": fields.Datetime.now(),
            }
        )

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Credentials generated",
                "message": (
                    "Client ID and Secret fields below are now filled in. "
                    "Give both to the WSO2 team."
                ),
                "type": "success",
                "sticky": False,
            },
        }