18.0.0.1 (20-March-2026) **
==========================================================
Created demo data for budget planning tier definition
Called the field map method to return budget planning model

18.0.0.2 (27-March-2026) **TB-260004
==========================================================
1. Added a validation to be applied on debt limit and deficit threshold while requesting for
review.

18.0.0.3 (27-March-2026) **TB-260004
==========================================================
1. Changed the User Error Validation warning message in the validation done in version
  18.0.0.2 as per requirement.

18.0.0.5 (01-April-2026) **TB-260004
==========================================================
1. Changed the User Error Validation warning message in the validation done in version
    18.0.0.2. So from this version onwards both error messages will be shown if there are
    both cases satisfied. (GP-ZB needs to update the version 4 when that become stable)

18.0.0.6 (02-April-2026) **JA-ZB
==========================================================
Removed state field from budget planning model.

18.0.0.7 (06-April-2026) **TB-260004,GP-ZB
==========================================================
1.Added authorized document validations in request approval. -TB-260004
2.Changed the position of notebook page of approval history. -TB-260004
3.Changed the defict threshold and debt limit validations. - GP-ZB

18.0.0.8 (08-April-2026) **GP-ZB
1.Changed the format of warning messsge of defict threshold and debt limit.

18.0.0.9 (28-April-2026) **TB-260003
==========================================================
1. Validations in Request for approval button are now only for general budget.
2. Added state and type in list view of planning.

18.0.0.10 (29-April-2026) **TB-260003
==========================================================
Removed state and budget category definitions from view and added via budget control module.

18.0.1.1 (12-May-2026) **TB-260004
==========================================================
1. Added one more validation docs method and replaced one existing method in request validation method.

18.0.1.2 (12-June-2026) **TB-210046
==========================================================
Rearrangement of the Approval Tab

18.0.1.3 (12-June-2026) **TB-210050
==========================================================
added validation to for checking the field to be more than zero.

18.0.1.4 (26-Nov-2026) **TB-210050
==========================================================
1. removed segment check and exception code.