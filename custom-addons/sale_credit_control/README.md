# Sales Credit Control (Odoo 18)

Stops sales from confirming orders for customers who are over their credit limit,
have overdue invoices, or are on credit hold. A manager approval step and a chatter
log record every override.

Standard Odoo only *warns* about credit limits. This module makes them *enforced*.

## Features
- **Real-time exposure** = open posted receivables + confirmed orders that are not invoiced yet (in company currency, multi-currency safe).
- **Credit limit enforcement**, using Odoo's own partner credit limit field. No duplicate data.
- **Overdue blocking**, with configurable grace days.
- **Credit hold** per customer with a reason. Only Credit Managers can set or release it, and this is enforced server-side.
- **Approval workflow** on quotations:
  - A red banner explains exactly why the order is blocked.
  - **Request Credit Approval** creates a to-do activity for every Credit Manager.
  - **Approve Credit** (Credit Managers only) is logged in the chatter and linked to the approved amount. If the total goes up after approval, the order is blocked again. Changing the customer resets approval.
- **Near-limit warning** banner (default 80% of the limit).
- **Credit Control tab** on the customer form: limit, receivables, open orders, exposure, available credit, overdue amount and age, and a status badge.
- **Sales ▸ Orders ▸ Credit Overview**: a list of all customers with usage bars and status.
- Customers confirming online (portal signature or payment) are never blocked.
- Includes automated tests.

## Installation
1. Copy the `sale_credit_control` folder into your addons path.
2. Apps ▸ Update Apps List ▸ install **Sales Credit Control**.

## Configuration
1. **Invoicing ▸ Settings ▸ Sales Credit Limit**: enable it and set an optional default limit.
2. **Sales ▸ Settings ▸ Credit Control**: overdue blocking, grace days, whether to count uninvoiced orders, and the warning threshold.
3. Set each customer's limit in **Customer ▸ Invoicing tab ▸ Credit Limit**. A limit of 0 means no limit.
4. Give approvers the **Credit Manager** group (Settings ▸ Users, under Extra Rights in developer mode). Sales Administrators get it automatically.

## Running tests
```
odoo-bin -d testdb -i sale_credit_control --test-tags /sale_credit_control --stop-after-init
```

## Notes
- Built and tested on Odoo 18.0 (Community and Enterprise compatible; depends on `sale` and `account`).
- For Odoo 17, change `<list>` to `<tree>` in `views/res_partner_views.xml`.
- To bypass the check from code, use `order.with_context(skip_credit_check=True).action_confirm()`.
