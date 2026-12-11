18.0.0.0.1 (08-SEP-2026) **TB-260003
==========================================================
- **Asset monetisation:** manages sale, rental, and lease of government assets through a monetisation-aware sale order.
- **Approval flow:** monetisation orders move Draft → Pending → Approved (tier validation) → confirmed Sales Order.
- **Rental & lease:** auto-generates a payment schedule on confirmation and invoices per instalment via Generate Invoices.
- **Contracts:** creates rental/lease contracts (auto or manual) linked to the order, asset, and counterparty.
- **Segments & analytics:** carries organisation segments to the invoice header and analytic distribution to invoice lines.
- **Asset lifecycle:** flags assets as sold/rented/leased on confirmation and enforces encumbrance so one asset isn't double-committed.

18.0.0.0.2 (09-SEP-2026) **TB-260003
==========================================================
Lease payment schedule now generates installments based on the selected lease periodicity (quarterly/semi-annual/yearly) instead of always monthly.
Return Rental now shows a confirmation, releases the assets for other processes, and blocks a second return with a clear message.
Added a Return Lease button with the same confirmation, asset-release, and already-returned validation as rental.

18.0.0.0.3 (11-SEP-2026) **TB-210046
==========================================================
1.Domain Correction for create invoice button 

18.0.0.0.4 (11-SEP-2026) **TB-210050
==========================================================
added feature to change sale state field keys string name based on monetization type


18.0.0.0.5 (11-SEP-2026) **TB-210046
==========================================================
1.Restrict the create and open options from many2one

18.0.0.0.6 (15-SEP-2026) **TB-260003
==========================================================
moved settings to new settings section.

18.0.0.0.7 (16-SEP-2026) **TB-210050
==========================================================
Domain correction to show the invoice button in asset sale.

18.0.0.0.8 (16-SEP-2026) **TB-210050
==========================================================
corrected the function to pass the segments data from coming from normal sale to invoice

18.0.0.0.9 (28-OCT-2026) **JA-ZB
==========================================================
1. Asset state correction - until all asset sale installment payments are paid asset remains in sale in progress state, once all payments done asset moves to sold state
2. Reminder email once invoice due date crosses the configured no of days 
3. Added payment state in sales payment schedule ids


18.0.0.1.0 (12-11-2026) **TB-210046
==========================================================
1. Added mandatory fields and validations.
2. New sequence for asset sales

18.0.0.1.1 (18-11-2026) **TB-210046
==========================================================
1. Removed the warnings.

18.0.0.1.2 (09-12-2026) **JA-ZB
==========================================================
1. Added in_payment state also to check if asset is sold 
2. reminder notification chat enabled