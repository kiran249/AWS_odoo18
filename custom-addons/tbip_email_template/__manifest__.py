# -*- coding: utf-8 -*-
{
    "name": "ImpactPro Email Templates",
    "version": "18.0.0.2",
    "summary": "Customize invitation, password reset, and 2FA email templates.",
    "description": """
    This module customizes the default invitation,
    password reset, and two-factor authentication email templates.""",
    "category": "Tools",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": ["auth_signup", "mail"],
    "images": ["static/description/icon.png"]
    ,
    "data": [
        "data/invitation_mail_template.xml",
        "data/password_change_template.xml",
        "data/mail_template_email_layout.xml",
        "data/password_reset_template.xml",
    ],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": False,
}
