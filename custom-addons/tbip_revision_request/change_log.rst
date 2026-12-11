18.0.0.0.1 (20-May-2026) **TB-260003
==========================================================
Renamed Change Request module to Revision Request convention.
Stripped legacy workflow, audit fields and reporting; kept only
the core fields: name, requestor, requested to, revision record,
requested date and description.

18.0.0.0.2 (12-June-2026) **TB-260003
==========================================================
Renamed Change Request module to Revision Request convention.
Stripped legacy workflow, audit fields and reporting; kept only
the core fields: name, requestor, requested to, revision record,
requested date and description.

18.0.0.0.3 (15-July-2026) **TB-260003
==========================================================
Added consumed flag and source_state_at_request snapshot to link approval outcome to revision creation.

18.0.0.0.4 (17-OCT-2026) **TB-260003
==========================================================
1. Made default true for Auto Create Revision on Approval boolean. 
2. Users who are reviewers (Todo by) on the source record. Only these users can be selected in Requested To.