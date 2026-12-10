{
    "name": "Customer Health Score",
    "summary": "Score every customer 0-100 from buying and payment behaviour, "
               "segment them (Champion, At Risk, Lost, ...) and alert "
               "salespeople when a good customer starts slipping away.",
    "description": """
Customer Health Score
=====================
Every night each customer gets a health score (0-100) and a segment, from:

* Recency: days since the last confirmed sales order.
* Frequency: number of confirmed orders in the last 12 months.
* Monetary: revenue in the last 12 months, ranked against all customers.
* Payment: average number of days invoices are paid late.

Segments: Champion, Loyal, Promising, New, Needs Attention, At Risk,
Hibernating, Lost. When a Champion or Loyal customer drops to At Risk,
Hibernating or Lost, the salesperson gets a to-do activity.

A daily snapshot keeps the history, so score trends can be analysed in
graph and pivot views.
""",
    "version": "18.0.1.0.0",
    "category": "Sales/Sales",
    "license": "LGPL-3",
    "depends": ["sale", "account"],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/customer_health_snapshot_views.xml",
        "views/res_partner_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "application": False,
}
