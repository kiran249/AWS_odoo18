{
    "name": "ImpactPRO Tier Validation Escalation",
    "summary": "Automates the escalation of tier reviews by forwarding unactioned approvals to the next reviewer using configurable timeout rules.",
    "version": "18.0.0.15",
    "category": "Tools",
    'author': 'Techno Brain Group',
    "website": "https://www.technobraingroup.com",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["tbip_base_tier_validation","tbip_base_tier_validation_forward"],
    "data": [
        'security/ir.model.access.csv',
        'data/cron.xml',        
        'data/mail_data.xml',
        'wizard/tier_validation_forward_wiz_view.xml',
        'views/tier_definition_views.xml',
        ],
    'images': "tbip_tier_validation_escalation/static/description/icon.png",
    
    'assets': {
    'web.assets_backend': [
        'tbip_tier_validation_escalation/static/src/xml/tier_review_widget_inherit.xml',
    ],
},
    
   
            
           
}