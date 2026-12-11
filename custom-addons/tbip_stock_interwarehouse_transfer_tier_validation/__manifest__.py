{
    "name": "ImpactPRO Inter-Warehouse Transfer Tier Validation",
    "summary": "Extends the functionality of inter-warehouse transfers to"
    " support a tier validation process.",
    "version": "18.0.0.3",
    "category": "Inventory",
    "website": "https://www.technobraingroup.com",
    "author": "Techno Brain Group",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": [
        "stock",
        "tbip_stock_interwarehouse_transfer",
        "tbip_base",
        "tbip_base_tier_validation",
        "tbip_tier_validation_history",
    ],
    "images": "tbip_stock_interwarehouse_transfer_tier_validation/static/description/icon.png",
    "data": [
        'data/tier_definition_data.xml',
        "views/stock_interwarehouse_transfer_views.xml",
    ],
}
