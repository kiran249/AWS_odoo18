18.0.0.0.1 (27-Aug-2026) **JA-ZB
------------------------------------------------------------
Created a module for the maintenance of Stamps and Valuable Documents

18.0.0.0.2 (9-SEP-2026) **TB-260003
------------------------------------------------------------
Changed denomination_value from Monetary to Float on product.template and stock.lot, resolving the related-field type mismatch with the cash module that was crashing database initialization.

18.0.0.0.3 (9-sept-2026) **JA-ZB
------------------------------------------------------------
1. corrected stamp purpose visibility
2. corrected stamp range split logic

18.0.0.0.4 (10-sept-2026) **JA-ZB
------------------------------------------------------------
1. Corrected serial range tracking field visibility
2. serial range tracking for products


18.0.0.0.5 (17-sept-2026) **JA-ZB
------------------------------------------------------------
1. Added serial range transfer in inter warehouse transfer

18.0.0.0.6 (20-Oct-2026) **JA-ZB
------------------------------------------------------------
1. Added a visibilty condition to stamp fields in picking lines when product is stamp

18.0.0.0.7 (11-Nov-2026) **JA-ZB
------------------------------------------------------------
1. Added a visibilty condition to stamp fields in picking lines, sale line, interwarehouse transfer lines when product is stamp
2. Inter-warehouse source range limited to ranges held at the source location; removed debug print.
3. Sale order stamp availability errors now show proper messages.
4. Stamps can only be issued / transferred from the location that holds the range.
5. Stamp receipts require a unique Manifest / Delivery Reference (not copied to backorders); duplicates blocked.
6. Receipt log extended: source document, received on / by, lines with range, quantity, face value and value; read-only.
7. Serial range locked once it has stock or moves; overlap checked on edit.
8. Stamp range filters (status / denomination / location) and serial-number search on Lots/Serial Numbers.
9. Stamp status mandatory on stamp ranges.
10. Cancel Stamps (inventory managers): splits the range as Cancelled and writes it off from stock with a scrap; reason logged.

18.0.0.0.8 (18-Nov-2026) **JA-ZB
------------------------------------------------------------
1. Renamed stamp denomination field value

18.0.0.0.9 (08-Dec-2026) **JA-ZB
------------------------------------------------------------
1. Enabled stamps without denominations
2. Stanp denominations will be used as unit price in sales
