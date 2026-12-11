{
    "name": "ImpactPRO Base Tier Validation Extension",
    "summary": "This module extends the Tier Validation framework to provide real-time user interface updates during approval workflows.",
    "version": "18.0.0.4",
    'category': 'Tools',
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["tbip_base_tier_validation","tbip_tier_validation_escalation","tbip_base_tier_validation_return","tbip_base_tier_validation_forward"],
    'images': "tbip_base_tier_validation_correction/static/description/icon.png",
    "data": [],
    "assets": {
        "web.assets_backend": 
        ['tbip_base_tier_validation_extension/static/src/js/form_controller.js'],
            
        },
}