18.0.0.1 (30-September-2026) **AK-ZB
==========================================================
1. New module extending tbip_data_remove for ImpactPRO custom models.
2. Removal Profiles (tbip.remove.data.profile): any model can be selected, with an optional domain to delete only the matching records.
3. Delete order computed from the PostgreSQL foreign keys (referencing tables first); nullable self / circular references are cleared first.
4. Dry-run check: delete order, row counts, blocking references (RESTRICT / NO ACTION) and SET NULL links; a blocked profile is refused before anything is deleted.
5. Each profile runs in one transaction: removed completely or rolled back completely.
6. Also removes messages, followers, activities, attachments, tier reviews and supporting documents of the deleted records; resets the selected sequences, date ranges included.
7. Module profiles: one per module prefix (tbip_*, system parametertbip_data_remove_enhancement.module_prefixes), created on install and by Load / Refresh Modules with the models defined by the installed modules; known transactions active, master data and new models inactive until reviewed, payment.cancellation excluded.
8. Add Models from Modules wizard to add every model a custom module defines.
9. Remove All runs the TBIP profiles before the core steps (their RESTRICT keys blocked account.analytic.account and account.account), skips the chart of accounts and projects, keeps the analytic segments, then cleans orphan links.
10. tbip_data_remove fixes: a failing table no longer aborts the following ones (savepoint per table), stock.production.lot mapped to stock.lot, every button reports and logs its result.
11. Remove Data Logs: user, date, rows deleted per table and errors of every run.
