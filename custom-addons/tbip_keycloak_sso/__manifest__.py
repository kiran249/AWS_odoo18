{
    'name': 'Keycloak Single Sign-On',
    'version': '18.0.1.0.0',
    'category': 'Hidden/Tools',
    'summary': 'Log in to Odoo with Keycloak (OpenID Connect)',
    'description': """
Adds a "Log in with Keycloak" button to the Odoo login page.

* The OAuth provider is created and kept up to date from the environment of
  the Odoo pod (ConfigMap sso-config): KEYCLOAK_URL, KEYCLOAK_INTERNAL_URL,
  KEYCLOAK_REALM and KEYCLOAK_ODOO_CLIENT_ID. It is refreshed each time the
  module is installed or upgraded.
* Tokens are checked against Keycloak's userinfo endpoint with a Bearer
  header, and must have been issued to Odoo's own client (azp claim).
* A Keycloak user whose verified e-mail matches exactly one existing Odoo user
  (login or e-mail) is linked to that user on the first login.
    """,
    'author': 'ImpactPRO',
    'depends': ['auth_oauth'],
    'data': [
        'data/auth_oauth_data.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
