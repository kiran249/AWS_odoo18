# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    'name': 'ImpactPRO Stock Inter-Warehouse Transfer',
    'version': '18.0.0.6',
    'category': 'Inventory',
    'summary': 'Push-style transfers between warehouses of the same company',
    'description': 'The "ImpactPRO Inter-Warehouse Transfer" module adds an '
                   'Inter-Warehouse Transfer document that lets users explicitly push '
                   'stock from one warehouse to another within the same company. '
                   'Confirming a transfer creates exactly two pickings - an OUT picking '
                   'at the source warehouse and an IN picking at the destination '
                   'warehouse - connected through the company internal transit '
                   'location, so both legs can be reviewed before any stock moves. The '
                   'document state is derived from the underlying picking states and '
                   'supports backorders. To keep this the only path for moving stock '
                   'across warehouses, the module also blocks any internal stock move '
                   'whose source and destination locations belong to different '
                   'warehouses.',
    'author': 'Techno Brain Group',
    'maintainer': 'Techno Brain Group',
    'website': 'https://www.technobraingroup.com',
    'depends': [
        'stock',"tbip_base","analytic","tbip_inventory_base","tbip_purchase_extension"
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/ir_sequence_data.xml',
        'views/stock_picking_views.xml',
        'views/stock_interwarehouse_transfer.xml',
    ],
    "images": "tbip_stock_interwarehouse_transfer/static/description/icon.png",
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
