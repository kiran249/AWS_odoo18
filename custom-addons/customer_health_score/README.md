# Customer Health Score (Odoo 18)

Every night each customer gets a **health score from 0 to 100** and a
**segment**, so the sales team sees at a glance who their best customers are
and who is quietly slipping away.

## How the score works

Four factors, each rated 1 to 5, combined with configurable weights:

| Factor | Measures | 5 = | Default weight |
|--------|----------|-----|----------------|
| Recency | Days since the last confirmed sales order | ≤ 30 days | 30 |
| Frequency | Confirmed orders in the last 12 months | ≥ 12 orders | 25 |
| Monetary | Untaxed revenue in the last 12 months, ranked against all customers | top 20% | 25 |
| Payment | Average days invoices due in the last 12 months were paid late (unpaid ones count until today) | on time | 20 |

Customers without invoices get a neutral payment rating (3).

## Segments

| Segment | Rule |
|---------|------|
| New | First order in the last 90 days, at most one order |
| Champion | Recency ≥ 4 and frequency ≥ 4 |
| Loyal | Recency ≥ 3 and frequency ≥ 3 |
| Promising | Recent (recency ≥ 4) but few orders |
| Needs Attention | Last order 3–6 months ago |
| At Risk | Last order 6–12 months ago, used to buy regularly |
| Hibernating | Last order 6–12 months ago, rarely bought |
| Lost | No order for more than a year |

When a **Champion** or **Loyal** customer drops to **At Risk**, **Hibernating**
or **Lost**, a note is posted on the customer and their salesperson gets a
to-do activity (once, not every night).

## Where to find it

- **Sales ▸ Orders ▸ Customer Health**: a board with one column per segment
  (also a list), with filters for late payers and declining revenue.
- **Customer form**: a heartbeat smart button with the score, and a
  **Customer Health** tab with all figures.
- **Sales ▸ Reporting ▸ Customer Health**: score history (graph, pivot, list),
  from a snapshot taken every night.
- **Sales ▸ Configuration ▸ Settings ▸ Customer Health**: weights, the drop
  alert, and **Compute Scores Now**.

## Notes

- Orders of contacts count for their company (commercial partner).
- Amounts are converted to the currency of the company the nightly job runs
  for (the main company).
- Scheduled action: *Customer Health: compute scores* (daily).

## Running tests

```
odoo-bin -d testdb -i customer_health_score --test-tags /customer_health_score --stop-after-init
```
