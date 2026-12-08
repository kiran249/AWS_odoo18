import base64
import json
import logging

from odoo import api, models
from odoo.exceptions import AccessDenied

_logger = logging.getLogger(__name__)


def jwt_claims(token):
    """Claims of a JWT, without checking its signature.

    Only used after Keycloak's userinfo endpoint has accepted the token, which
    proves it is genuine and not expired.
    """
    try:
        payload = token.split('.')[1]
        payload += '=' * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload.encode('ascii')))
    except (AttributeError, IndexError, ValueError, UnicodeError):
        return {}
    return claims if isinstance(claims, dict) else {}


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def _auth_oauth_validate(self, provider, access_token):
        validation = super()._auth_oauth_validate(provider, access_token)
        oauth_provider = self.env['auth.oauth.provider'].browse(provider)
        if oauth_provider.tbip_is_keycloak:
            # Every client of the realm gets tokens userinfo accepts; only take
            # tokens that were issued to Odoo's own client.
            authorized_party = jwt_claims(access_token).get('azp')
            if not authorized_party or authorized_party != oauth_provider.client_id:
                _logger.warning("Keycloak token for client %r refused (expected %r)",
                                authorized_party, oauth_provider.client_id)
                raise AccessDenied()
        return validation

    @api.model
    def _auth_oauth_signin(self, provider, validation, params):
        oauth_provider = self.env['auth.oauth.provider'].browse(provider)
        if oauth_provider.tbip_is_keycloak:
            self._tbip_link_keycloak_user(oauth_provider, validation)
        return super()._auth_oauth_signin(provider, validation, params)

    @api.model
    def _tbip_link_keycloak_user(self, oauth_provider, validation):
        """Link an existing Odoo user to a Keycloak account by verified e-mail."""
        oauth_uid = validation.get('user_id')
        email = (validation.get('email') or '').strip()
        if not oauth_uid or not email or validation.get('email_verified') is not True:
            return False
        Users = self.sudo().with_context(active_test=False)
        if Users.search_count([('oauth_uid', '=', oauth_uid),
                               ('oauth_provider_id', '=', oauth_provider.id)]):
            return False
        candidates = Users.search(['|', ('login', '=ilike', email), ('email', '=ilike', email)])
        if len(candidates) != 1:
            if candidates:
                _logger.warning("Keycloak e-mail %s matches %d Odoo users; not linking.",
                                email, len(candidates))
            return False
        user = candidates
        if not user.active:
            return False
        if user.oauth_uid:
            # Already linked to another account (Keycloak or another provider).
            _logger.warning("Odoo user %s is already linked to an OAuth account; not linking.",
                            user.login)
            return False
        user.write({'oauth_provider_id': oauth_provider.id, 'oauth_uid': oauth_uid})
        _logger.info("Linked Odoo user %s to Keycloak account %s", user.login, oauth_uid)
        return True
