18.0.0.1 (31-Aug-2026) **TB-260003, **TB-210050, **TB-210046
==========================================================
Module creation for asset acquisition and register process along with registration of asset from project and Receipts.

18.0.0.2 (08-Sep-2026) **TB-260003, **TB-210050
==========================================================
changes in acquisition cost related to PO, Journal entry for manual source is handled

18.0.0.3 (10-Sep-2026) **TB-210050
==========================================================
removing the validation which includes project needs to have payment made when creating asset.

18.0.0.4 (11-09-2026) **TB-210050
==========================================================
removed groups linked to assets

18.0.0.5 (15-09-2026) **TB-260003
==========================================================
Restricted source to Manual/State Asset System (with a migration mapping old records to Manual), 
excluded Purchase from acquisition method, limited vendor to approved partners, made segment1 and Province mandatory, 
and added validations for capitalisation threshold and service-date-not-before-acquisition-date.

18.0.0.6 (15-09-2026) **TB-260003
==========================================================
Same fail-closed guard applied to the request form's location dropdowns.

18.0.0.7 (19-OCT-2026) **TB-13430
==========================================================
Parent Asset can now be selected directly on a continuing project, beside Parent Project.
Picking one switches off the automatic link that walked the parent project chain.

18.0.0.8 (29-10-2026) **TB-210046
==========================================================
1. Clarify the distinction between Location and Geolocation fields on the manual asset registration screen.
2. Ensure the system correctly identifies whether an asset originates from a procurement contract or a Purchase Order (PO).
3. Categorize project asset funding into Funding Type, Funding Source, and Funding Agency for accurate classification.
4. Use the specific asset code instead of the project code as the primary identifier when revaluing assets due to improvements, expansions, or modifications.

18.0.0.9 (12-11-2026) **TB-210046, JA-ZB
==========================================================
1. Added mandatory fields and validations.
2. Added configurable acquisition methods

18.0.1.0 (04-12-2026) **TB-210046
==========================================================
1. Removed the location hiding from manually

18.0.1.1 (08-12-2026) **TB-210046
==========================================================
1.Restrict the Vendor field as mandatory only for the Donation/Gift acquisition type.
2.Automatically fetch the user's allowed organisations during asset creation.

18.0.1.2 (08-12-2026) **JA-ZB
==========================================================
1. Payment smart button label changes

18.0.1.3 (09-12-2026) **TB-210046
==========================================================
1. Updated the asset registry creation process to include depreciation details.