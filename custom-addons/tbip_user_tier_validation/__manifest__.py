{
    "name": "ImpactPRO User Tier Validation",
    "summary": "Extends the functionality of User to "
    "support a tier validation process.",
    "version": "18.0.0.17",
    "category": "Contacts",
    'author': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["tbip_base","tbip_base_tier_validation","tbip_tier_validation_history"],
    'images': "tbip_user_tier_validation/static/description/icon.png",
    'post_init_hook': 'post_init_hook',
    "data": [
        'security/security.xml',
        'data/mail_data.xml',
        'views/res_users_views.xml',
       
        ],
}