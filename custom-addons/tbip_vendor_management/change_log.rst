
18.0.0.0 (11-June-2026) **SB
==========================================================

* Added Constrain method for TIN number format
* Introduced Branch_id in res_partner_bank
* Changed page string in res_partner


18.0.0.1 (20-July-2026) **SB
==========================================================

* Updated Constrain method for TIN number format
* Added new field supplier_reference
* updated write method to create a sequence for supplier_reference

18.0.0.2 (20-July-2026) **SB
==========================================================

* Updated the vendr form view by hiding Sales&Purchase page
* Updated TIN Validation to include 12 digits for company 

18.0.0.3 (21-July-2026) **SB
==========================================================
* Updated TIN Validation only for parent company/individuals 

18.0.0.4 (07-August-2026) **SB
==========================================================
* Removed TIN validation from Create Method

18.0.0.5 (10-September-2026) **SB
==========================================================
* Added New Selection Field in res_partner to distinguish Between Local & Foriegn Vendors
* Added new field in res_partner_bank for bank swift/bic code

18.0.0.6 (23-September-2026) **SB
==========================================================
* Added New constrain method _check_acc_number_digits_only in res_partner_bank
* Updated _check_vendor_tin method and added super method for create()

18.0.0.7 (24-September-2026) **SB
==========================================================
* Removed _check_vendor_tin method and added common method _validate_vendor_tin() called from create() and write()

18.0.0.8 (23-October-2026) **SB
==========================================================
* Added new method _check_vendor_bank_account() in ResPartner.
* Introduced BankAccSpecialChar to handle special char validation
* New field bank_special_char_ids in class ResBank 
* Added _check_acc_number_chars() in class ResPartnerBank

18.0.0.9 (05-November-2026) **SB
==========================================================
* Introduced new class MajorChangeConfiguration for handling major field MajorChangeConfiguration
* Updated class ResPartnerBank to add new field and field widget
* Updated class ResPartner for handling business rule validations regarding field value justification
* Updated manifest file by adding "tbip_web_field_char_counter" in depends

18.0.0.10 (08-November-2026) **SB
==========================================================
1. Added beneficiary.type model, its corresponding views and security 

18.0.0.11 (15-November-2026) **SB
==========================================================
1. Updated _has_major_changes() in class ResPartner to restrict major change check on initial creation

18.0.0.12 (15-November-2026) **SB
==========================================================
1. Updated _has_major_changes() in class ResPartner to check substatus only for suspended and Blacklisted
2. New field in ResPartnerBank