18.0.0.0.1 (7-Sept-2026) **JA-ZB
------------------------------------------------------------
1. Created a module for the maintenance of stock of cheques

18.0.0.0.2 (9-Sept-2026) **JA-ZB
------------------------------------------------------------
1. Corrected the visibility condition of cheque related fields in payment
2. Corrected the cheque book completion logic

18.0.0.0.3 (10-Sept-2026) **JA-ZB
------------------------------------------------------------
1. Corrected the chequebook completion logic

18.0.0.0.4 (11-Sept-2026) **JA-ZB
------------------------------------------------------------
1. Completion picking smart button in chequebooks

18.0.0.0.5 (15-Sept-2026) **JA-ZB
------------------------------------------------------------
1. Added cheque limit under asset monetisation settings

18.0.0.0.6 (16-Sept-2026) **JA-ZB
------------------------------------------------------------
1. Added duplication prevention logic of chequebooks
2. Added reissuance logic when cheque is cancelled

18.0.0.0.7 (17-Sept-2026) **JA-ZB
------------------------------------------------------------
1. Added cheque transfer facility in inter warehouse transfer

18.0.0.0.8 (17-Sept-2026) **JA-ZB
------------------------------------------------------------
1. Internal transfer upon cheque low stock automatic creation
2. Cheque cancellation on payment cancellation
3. Reset to draft method

18.0.0.0.9 (24-Sept-2026) **TB-260004
------------------------------------------------------------
1. Added payment order line model.
2. Implemented the fields and methods to manage the cheque approval and management
   and selection of chequbook and leaf from Treasury payment order.
3. New wizard implemented to support the requirement above.

18.0.0.0.10 (25-Sept-2026) **TB-260004
------------------------------------------------------------
1. Removed some Translations

18.0.0.0.11 (27-Sept-2026) **TB-260004
------------------------------------------------------------
1. Update computed method of wizard in cheque details update.

18.0.0.0.12 (29-Oct-2026) **TB-260004
------------------------------------------------------------
1. Made a method to autopopulate next cheque leaf in sequence and its serial no as well in payment forma nd wizard form for cheque update.
2. Method to remove existing cheque values when dependent fields changes in payment and wizard for cheque update.

18.0.0.0.13 (17-Nov-2026) **SB
------------------------------------------------------------
1. Updated purchase_order_views to add a domain for field bank_account_id

18.0.0.0.14 (17-Nov-2026) **JA-ZB
------------------------------------------------------------
1. Overlap check while generating cheque leaves is now per bank account (leaves and entered ranges of other books); range locked once leaves are generated.
2. Cheque books are created only when the receipt is done, using the received quantity.
3. Inter-warehouse transfer of chequebooks updates the book location on both legs (transit, then destination) and checks books against quantity; book location updated only when the transfer is done.
4. Moves with different chequebooks are no longer merged; chequebooks locked after the transfer is confirmed; cheque columns shown only when the transfer has cheque lines.
5. Purchase order: Bank Account required on cheque lines (checked on confirmation); Bank shown from the selected bank account; cheque columns shown only for cheque products.
6. Product: cheque products must have a Cheque Type and a Booklet Type attribute (new 'Cheque Attribute' on attributes); Leaves per Booklet required and defaulted from the Booklet Type value.
7. Chequebook: Cheque Product required; a book cannot be submitted or approved before its leaves are generated.
8. Cheque issue: book, leaf and cheque number required; leaf must belong to the selected approved book and be unused; book bank account must match the payment journal bank account.
9. Cheque payments cannot be marked Paid or Rejected before the cheque is issued.
10. Payment cancellation / reset to draft records the real cancellation reason on the cheque; cleared cheques are not cancelled.
11. Bounce notification no longer fails when the payment has no bill.
12. Cheque Management: chatter added for status history; valid status transitions enforced (cleared is final); Reset to Draft only for cancelled, not reissued cheques, accounting managers only.
13. Low cheque stock: unused leaves counted across all approved books per location, product and bank account (alert when below the limit); new daily scheduled action creates a To-Do for the location's responsible user.

18.0.0.0.15 (18-Nov-2026) **JA-ZB
------------------------------------------------------------
1. Cheque Management: Cleared On, Bounced On, Cancelled On set automatically on status change; treasury location stored at issue.
2. New setting: Stale Cheque After (days).
3. New Cheques > Reports menu for cheque reports.

18.0.0.0.16 (09-Dec-2026) **TB-260004
------------------------------------------------------------
1. cheque buttopn for update leaf in payment order line visibility modified.