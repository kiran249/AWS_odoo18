{
    "name": "ImpactPRO Employee Enhancement",
    "summary": "Extends the functionality of HR Employee Model to support Import Employee Master Data fetaure with new extra fields.",  
    "version": "18.0.0.5",
    "category": "Employees",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["hr","tbip_base",],
    'images': "tbip_employee_enhancement/static/description/icon.png",
    "data": [
        'security/ir.model.access.csv',
        'wizard/employee_import_wizard_views.xml',
        'views/hr_employee_views.xml',
        # 'views/hr_cadre_views.xml',
        # 'views/hr_grade_views.xml',
        # 'views/menu.xml'

        ],
    'assets': {
    'web.assets_backend': [
        'tbip_employee_enhancement/static/src/xml/employee_import_cog.xml',
        'tbip_employee_enhancement/static/src/js/employee_import_cog.js'
    ],
    },    
   
    'external_dependencies': {'python': ['pandas']},
}