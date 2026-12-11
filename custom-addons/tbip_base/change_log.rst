
18.0.0.1.8 (27-March-2026) **GP-ZB
==========================================================
Added sequence number for account groups.

18.0.0.1.9 (02-April-2026) **TB-260004
==========================================================
Added auth documents and substatus in settings technical menu. You can create docs with the model we want to see
this feature and add the respective one2many in their module and inherit the mixin model.

18.0.0.1.10 (06-April-2026) **TB-260004
==========================================================
Changed the sequence of ImpactPRO Configurations to zero.

18.0.0.1.11 (06-April-2026) **TB-260004
==========================================================
1. Added validation for preventing the saving a record with adding expiry date
and without the file.
2. Added chatter in auth documents template view.


18.0.0.1.12 (28-April-2026) **SR-ZB
==========================================================
Users & Companies to Users &Organizations,compnay name to organization

18.0.0.1.13 (29-April-2026) **GP-ZB
==========================================================
Renamed sub menu companies to Organizations.
Changed the list and form label as Organizations.

18.0.0.1.14 (30-April-2026) **GP-ZB
==========================================================
Removed warnings related to this module.

18.0.0.1.15 (07-May-2026) **TB-210050
==========================================================
Adding the user name field to install tbip_web_user_menu_visible when checked

18.0.0.1.16 (11-May-2026) **TB-260004
==========================================================
1. Removing Res Partner Authorization Docs model, partner one2many field, its associated validation methods.
   Now onwards single model AuthDocumentRecord is acting as the model for documents upload
2. Res Partner model inherited Authorization Mixin model and its one2many in views also updated in matching
    with new code.

(07-May-2026) **TB-210050
==========================================================
3. Changed string of enable_user_name_visible by TB-210050
4.Changed the help attribute of user menu settings of res config settings model by TB-210050

18.0.0.1.17 (12-May-2026) **TB-260004
==========================================================
1. Updated Security File - Removed the access line for res partner auth document model.

18.0.0.1.18 (15-May-2026) **TB-210046 **TB-260003
==========================================================
1.Add Domain for Auth Document
2.Change the Validity Field Label to Min. Validity
3.Menuitem without Action made as bold.

18.0.0.1.19 (19-May-2026) **TB-210046
==========================================================
1.Translation for auth.document

18.0.0.1.20 (20-May-2026) **TB-210046
==========================================================
Sequence generation in Auth Document issued Fixed

18.0.0.1.21 (02-JUN-2026) **SR-ZB
==========================================================
Bill Type , Beneficiary type

18.0.0.1.22 (02-JUN-2026) **SR-ZB
==========================================================
Menu arrange ,translate

18.0.0.1.23 (03-JUN-2026) **SR-ZB
==========================================================
View order change in manifest

18.0.0.1.24 (04-JUN-2026) **SR-ZB
==========================================================
Bill type,Beneficiary Type change

18.0.0.1.25 (05-JUN-2026) **SR-ZB
==========================================================
Journal model,Bank Details

18.0.0.1.26 (18-JUN-2026) **TB-210050
==========================================================
Added the translate=True to account chapter name field.

18.0.0.1.27 (22-JUN-2026) **TB-210050
==========================================================
modified compute function for complete_name field in analytic account and plan to support translation

18.0.0.1.28 (01-JUl-2026) **SR-ZB
==========================================================
Bill type name change.

18.0.0.1.29 (13-JUl-2026) **SR-ZB
==========================================================
Boolean For payroll module  install and account setting for payroll journal entries.
Removes the install of cash release plan from boolean enable cash plan.

18.0.0.1.30 (16-JUl-2026) **SR-ZB
==========================================================
Record rule for allowed segment in accont.move and account.payment .

18.0.0.1.31 (17-JUl-2026) **SR-ZB
==========================================================
Change in Record rule for allowed segment in accont.move and account.payment .

18.0.0.1.32 (18-JUl-2026) **SR-ZB
==========================================================
Segments is bill types.

18.0.0.1.33 (18-JUl-2026) **SR-ZB
==========================================================
List view of bill types change.

18.0.0.1.34 (23-JUl-2026) **SR-ZB
==========================================================
Treasury Type add in journal and payment.

18.0.0.1.35 (26-JUl-2026) **GP-ZB,SR-ZB
==========================================================
Analytic distribution default get change in account move line.

18.0.0.1.36 (27-JUL-2026) **TB-210050
==========================================================
Adding the enable_duplicate_autocomplete field to install tbip_duplicate_autocomplete when checked\

18.0.0.1.37 (28-JUL-2026) **TB-210046
==========================================================
1.Improve authorization document validation during the record save process.

18.0.0.1.38 (30-JUL-2026) **TB-210046
==========================================================
1.Remove Authorisation validation from data creation 

18.0.0.1.39 (28-JUL-2026) **TB-210046
==========================================================
1.Remove authorization document validation during the record save process.

18.0.0.1.40 (13-AUG-2026) **SR-ZB
==========================================================
Analtytic issue fix in bill.

18.0.0.1.41(18-AUG-2026) **SR-ZB
==========================================================
Treasury Type fix.

18.0.0.1.42(08-SEP-2026) **DB
==========================================================
Added Segments in COA

18.0.0.1.43(10-SEP-2026) **DB
==========================================================
Removed Segments in COA (as requested)

18.0.0.1.44(16-SEP-2026) **DB
==========================================================
Added a confirm dialog upon o2m line deletion

18.0.0.1.45(16-SEP-2026) **DB
==========================================================
1.Updated the authorization document validation within the onchange method.

18.0.0.1.46(23-SEP-2026) **SB
==========================================================
1.Added new field attribute for 'vat' in res_partner.
2. Updated _check_mobile method

18.0.0.1.47(13-OCT-2026) **JA-ZB
=====================================================
1. Fixed RecursionError in _compute_complete_name of account.analytic.account during bulk import/write (used prefetch_fields=False).

18.0.0.1.48(08-NOV-2026) **SB
==========================================================
1. Updated manifest and models init to remove beneficiary type