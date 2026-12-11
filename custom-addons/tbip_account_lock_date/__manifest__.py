{
	"name": "ImpactPRO Account Lock  Date",
	"version": "18.0.0.9",
	"summary": "Provides global, soft, and hard lock dates for specified models and journals to control the creation and modification of records before the configured lock date, and also organization specific.",
	"description": """
	Provides global, soft, and hard lock dates for specified models and journals to control the creation and modification of records before the configured lock date, and also organization specific.
	""",
	
	
	"category": "Accounting",
	"author": "Techno Brain Group",
	"website": "https://www.technobraingroup.com",
	"module_type": "official",
	"depends": [
	    "account",
		"analytic",
		"tbip_base",
		"tbip_payment_processing",
	],
	
	"data": [
	    "security/ir.model.access.csv",
		"views/account_hard_lock_views.xml",   
        "views/account_analytic_account_views.xml",
        # "views/res_config_settings_views.xml",
        "wizards/account_update_lock_to_date.xml",
        "wizards/hard_lock_audit_document_wizard_views.xml",
	],
	
	"images": "tbip_account_lock_date/static/description/icon.png",
	"license": "LGPL-3",
	"installable": True,
	"auto_install": False,
	"application": True,
	

}
