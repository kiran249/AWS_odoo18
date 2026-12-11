# -*- coding: utf-8 -*-
{
    "name": "ImpactPRO TaxRIS Integration",
    "version": "18.0.0.17",
    "summary": "ImpactPRO TaxRIS Integration",
    "description": """ 
        ImpactPRO TaxRIS Integration
        =============================

        Integrates IFMIS (Odoo) with TaxRIS/ASYCUDA for domestic tax revenue
        collection and reconciliation, routed through the WSO2 API Gateway.
    """,
    "category": "Accounting",
    "author": "Techno Brain Group",
    "website": "https://www.technobraingroup.com",
    "depends": ['account','tbip_auth_jwt','tbip_base','base','tbip_integration','tbip_revenue_recording'],
    "external_dependencies": {"python": ["pyjwt"]},
    'images': "tbip_taxris_integration/static/description/icon.png",
    "data": [
        'security/ir.model.access.csv',
        'data/taxris_sequence.xml',
        'wizard/bill_inquiry_wizard_view.xml',
        'views/integration_configuration_view.xml',
        'views/revenue_receipt_view.xml',
    ],
    
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
    "application": True,
}
