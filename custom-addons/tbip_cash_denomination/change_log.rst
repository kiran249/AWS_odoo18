18.0.0.0.1 (02-September-2026) **TB-260003
==========================================================
- **Cash denomination:** captures the note/coin breakdown backing a cash payment, tied to the payment record.
- **Journal scope:** all denomination validations and buttons trigger only when the payment's journal type is Cash.
- **Cash transfer:** generates a linked stock transfer for the physical cash movement, opened via a smart button.
- **Confirmation control:** a cash payment can't be posted/paid until its linked cash transfer is validated (Done).
- **Wizard entry:** the Cash Denominations button opens a wizard to record denominations while the payment is in draft.
- **Treasury fit:** designed for cash-basis treasury operations, keeping bank and other journal payments completely unaffected.

18.0.0.0.2 (08-September-2026) **TB-210050
==========================================================
Added domain to location field in cash Denomination to show the records which have same segments combination as it is in payment along with cash treasury true.

18.0.0.0.3 (09-SEP-2026) **TB-260003
==========================================================
The module now auto-creates the two cash operation types (Cash Receipt and Cash Payment) on install.


18.0.0.0.4 (11-SEP-2026) **TB-260003
==========================================================
Bug fix while doing the confirming the cash denominations in payments - Import json error.


18.0.0.0.5 (16-SEP-2026) **TB-260003
==========================================================
Cash transfer is now auto-validated on payment confirm, for both cash receipt and cash payment. 
The transfer is forced to Done directly (bypassing tier validation), 
so it no longer has to be validated manually before confirming the payment.

18.0.0.0.6 (27-SEP-2026) **TB-260004
==========================================================
updated denominations buttons visibility.

18.0.0.0.7 (11-NOV-2026) **JA-ZB
==========================================================
1. Cash denominations are mandatory for Cash-journal payments: the payment cannot reach Paid without them.
2. Negative denomination counts are rejected on wizard confirm; at least one count must be greater than zero.
3. Fixed access error when a cashier re-enters denominations for a payment (old draft record/transfer removed with sudo).
4. Currency Denomination Master (cash.currency.denomination): denominations maintained per currency on the currency form (Accounting > Configuration > Currencies) and in Accounting > Configuration > Cash Denominations; accounting managers only.
5. Each denomination is backed by a stock product created automatically in the Cash category (or an existing cash product can be linked); balances, transfers and stock checks keep working.
6. Cash Denominations wizard loads the active denominations of the payment currency; the Cash Item field and the Default Cash Item setting are no longer used. A clear message is shown when a currency has no denominations.
7. Migration: existing Default Cash Item variants (Cash LAK) are linked to denominations of the company currency; no stock is moved.

18.0.0.0.8 (18-NOV-2026) **JA-ZB
==========================================================
1. Denomination picking log warning removal

18.0.0.0.9 (03-DEC-2026) **TB-260004
==========================================================
1. Removed invisibility managing attributes.
2. boolean added for supporting cash mode for checked organisations only.


18.0.0.0.10 (08-DEC-2026) **JA-ZB
==========================================================
1. Boolean added for supporting cash mode for checked organisations only.

18.0.0.0.11 (08-DEC-2026) **JA-ZB
==========================================================
1. Bug fix

18.0.0.0.12 (09-DEC-2026) **JA-ZB
==========================================================
1. Cash-journal payments created from an invoice/bill (Pay button) are now kept in draft so the denominations can be entered first. The invoice stays unpaid until the payment is posted, then the cash transfer is validated and the invoice is reconciled.
2. Cancelling a cash payment whose cash transfer is Done now reverses the notes back to the treasury (skipped if already returned by hand; a receipt is blocked if its notes are no longer in the safe).