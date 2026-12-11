18.0.0.0.1 (17-Aug-2026) **GP-ZB
==========================================================
New module for Revenue recording Processes.

18.0.0.0.2 (20-Aug-2026) **GP-ZB
==========================================================
Added journal field in revenue receipt.Added payment mode field in journals.

18.0.0.3 (28-Aug-2026) **SR-ZB
==========================================================
Fund mangement With The Manual Treasury Collection and Transfer with fund type(Zero Balance).

18.0.0.4 (03-SEP-2026) **SR-ZB
==========================================================
Fund Transfer handle if the payment type is cheque.

18.0.0.5 (09-SEP-2026) **GP-ZB,SR-ZB
==========================================================
*Added validations for valid from,valid to,state approved,is lending agency for payer.Also added revenue payer flag in partner.
*Payment mode in journal made as m2m Allowed payment modes, put that domain in mode field in revenue receipt form.
*Added some more fields in payemnt receipt print.
*Passed the treasury type when create journal entry.
*Added bank account field in form. 
*Added domain to list only correspondng organization's journal in revenue receipts.
*Added fund management functionalities.
*Added cheque no and external ref no fields in revenue receipts.

18.0.0.6 (18-SEP-2026) **SR-ZB
==========================================================
Fund Transfer handle for customer invoice.

18.0.0.7 (24-SEP-2026) **SR-ZB
==========================================================
Fund Transfer handle for customer invoice issue fix.

18.0.0.8 (27-SEP-2026) **GP-ZB
==========================================================
Placed the payment mode above journal.
Removed the entry creation and journal field itself  when payment mode is cheque.
Corrected the labels and domain for journal fields. 

18.0.0.9 (28-SEP-2026) **GP-ZB
==========================================================
Added cheque no and invoice no in excel download template
Corrected the payment mode listing in revenue receipt excel template

18.0.0.10 (08-OCT-2026) **SR-ZB
==========================================================
1)List only cash,cheque for payment in manual treasury clollection.
2)Remove Geo-Location from Revenue Collection. 

18.0.0.11 (09-OCT-2026) **SR-ZB
==========================================================
Currency conversion for revenue recording.

18.0.0.12(20-OCT-2026) **SR-ZB
==========================================================
Menu for fund management.

18.0.0.13(28-OCT-2026) **SR-ZB
==========================================================
Remove allowed payment mode from journal.

18.0.0.14(12-Nov-2026) **DB
==========================================================
Added restriction for deleting the revenue.receipt records

18.0.0.15(17-Nov-2026) **TB-210054 
==========================================================
Changed the unlink records description
Added new Daily Collection Report

18.0.0.16(24-Nov-2026) **TB-210054 
==========================================================
Added bank deposit model
Changed the journal entry creation of cheque receipts

18.0.0.17(26-Nov-2026) **SR-ZB
==========================================================
1)Reports Manual Deposit Forms,Deposit Form Status,Defaced Deposit Forms,Cancelled Deposit Forms,Part-Paid Deposit Forms.
2)Cheque status in RR using cheque statement import.

18.0.0.18(10-Dec-2026) **DB
==========================================================
1. Revenue receipt's revenue account field to be replace with new o2m table

18.0.0.19(10-Dec-2026) **DB
==========================================================
1. Deposit bank - change the m2on revenue acnt to one2many and add segments in revenue lines