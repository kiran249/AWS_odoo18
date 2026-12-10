{
    "name": "Sales Credit Control",
    "summary": "Block sales orders for customers over their credit limit, "
               "with overdue invoices or on credit hold, with manager approval.",
    "description": """
Sales Credit Control
====================
* Enforces the native partner credit limit (Invoicing > Settings > Sales Credit Limit)
  instead of only showing a warning.
* Real-time exposure: open receivables + confirmed-but-uninvoiced sales orders.
* Blocks customers with overdue invoices (configurable grace days).
* Manual "credit hold" per customer, reserved to Credit Managers.
* Approval workflow on quotations: request approval (creates activities for
  credit managers), approve (logged in chatter, tied to the approved amount).
* Credit Overview list of all customers with status badges.
""",
    "version": "18.0.1.0.0",
    "category": "Sales/Sales",
    "author": "Your Company",
    "website": "https://www.example.com",
    "license": "LGPL-3",
    "depends": ["sale", "account"],
    "data": [
        "security/security.xml",
        "views/res_partner_views.xml",
        "views/sale_order_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
}
