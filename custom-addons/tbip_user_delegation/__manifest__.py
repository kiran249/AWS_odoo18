{
    "name": "ImpactPRO User Delegation",
    "summary": "Enables automatic delegation of pending tier approvals based on user-defined delegation rules, validity dates, and approval sequence, ensuring continuity of approvals when users are unavailable.",
    "version": "18.0.0.14",
    "category": "Contacts",
    'author': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["tbip_base_tier_validation","tbip_base_tier_validation_forward","tbip_base_tier_validation_return"],
    'images': "tbip_user_delegation/static/description/icon.png",
    "data": [
        'data/cron.xml',
        'security/ir.model.access.csv',
        'security/security.xml',
        'views/res_users_views.xml',
        'views/user_delegation_views.xml'
        ],
}