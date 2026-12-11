{
    'name': 'ImpactPRO PDF Template',
    'version': '18.0.0.0.3',
    'category': 'Technical',
    'summary': 'Reusable master PDF templates configured per model',
    'description': 'Master registry of HTML PDF templates with dynamic '
                   'placeholders, configured per model and selectable on '
                   'records via a shared mixin.',
    'author': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'license': 'LGPL-3',
    'depends': ['base', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'views/pdf_template_views.xml',
    ],
    'images': 'tbip_master_pdf_templates/static/description/icon.png',
    'installable': True,
    'application': True,
    'auto_install': False,
}
