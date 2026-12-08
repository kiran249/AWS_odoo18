import logging
import os

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class AuthOAuthProvider(models.Model):
    _inherit = 'auth.oauth.provider'

    tbip_is_keycloak = fields.Boolean(compute='_compute_tbip_is_keycloak')

    def _compute_tbip_is_keycloak(self):
        keycloak = self.env.ref('tbip_keycloak_sso.provider_keycloak', raise_if_not_found=False)
        for provider in self:
            provider.tbip_is_keycloak = bool(keycloak) and provider.id == keycloak.id

    @api.model
    def _tbip_keycloak_settings(self, environ=None):
        """Provider values from the environment, or None when KEYCLOAK_URL is unset."""
        environ = os.environ if environ is None else environ
        public_url = (environ.get('KEYCLOAK_URL') or '').strip().rstrip('/')
        if not public_url:
            return None
        # Odoo calls userinfo from the server; inside the cluster the Service
        # name is more reliable than the node's address.
        internal_url = (environ.get('KEYCLOAK_INTERNAL_URL') or public_url).strip().rstrip('/')
        realm = (environ.get('KEYCLOAK_REALM') or 'odoo').strip()
        client_id = (environ.get('KEYCLOAK_ODOO_CLIENT_ID') or 'odoo').strip()
        return {
            'client_id': client_id,
            'auth_endpoint': f'{public_url}/realms/{realm}/protocol/openid-connect/auth',
            'validation_endpoint': f'{internal_url}/realms/{realm}/protocol/openid-connect/userinfo',
            'data_endpoint': False,
            'scope': 'openid profile email',
            'enabled': True,
        }

    @api.model
    def _tbip_keycloak_sync(self):
        provider = self.env.ref('tbip_keycloak_sso.provider_keycloak', raise_if_not_found=False)
        if not provider:
            return False
        values = self._tbip_keycloak_settings()
        if values is None:
            _logger.info("KEYCLOAK_URL is not set; the Keycloak login provider is left unchanged.")
            return False
        provider.sudo().write(values)
        # Send the token as "Authorization: Bearer ..." to userinfo, which is
        # what Keycloak expects (instead of an access_token query parameter).
        self.env['ir.config_parameter'].sudo().set_param('auth_oauth.authorization_header', '1')
        _logger.info("Keycloak login provider set to %s", values['auth_endpoint'])
        return True
