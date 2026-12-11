18.0.0.1 (19-June-2026) **DB
==========================================================

1. Created Staging Data Models

2. API Integration (Inbound Interfaces)
* Developed inbound REST API controllers for receiving data from WSO2.
* Implemented payload processing and staging data creation.

3. Audit Logging Framework
* Created Audit Log Entry model: audit log creation for failed API requests and exceptions.

4. Automated Validation (Cron Job)

5. Payment Request Processing
* Linked payment requests with debt schedules.

6. Vendor Bill Integration
* Implemented automatic Vendor Bill creation after successful validation.

7. Added payment status tracking based on Vendor Bill payment state.

8. Added Template-Based & File Upload Framework

18.0.0.2 (19-June-2026) **DB
==========================================================

1.Changed the version of manifest and commit again

18.0.0.3 (22-June-2026) **DB
==========================================================

1.Changed the module name
2.File Upload - upload excel file implementation(sample)

18.0.0.4 (24-June-2026) **DB
==========================================================

1.Changed Debt Management menu from a standalone application menu to a menu item under Accounting.

18.0.0.5 (26-June-2026) **DB
==========================================================

1.Changed Module name
2.Deleted the Configuration Table and other unwanted files
3.Added tbip_integration module dependency 
4.Menu structure changed

18.0.0.6 (20-July-2026) **DB
==========================================================

1.Added Audit Log retention
2.Added Bill Type and Passed when vendor bill is created
3.Add fields for account configuration in Debt schedule staging model
4.Added Country field in Lender/Staging Model
5.Encumbrance created for debt schedule and Reversal Encumbrance Created when vendor bill is posted

18.0.0.7 (22-July-2026) **DB
==========================================================

1. Added Account fields in Debt Schedule/Payment Request/Disbursement Schedule staging models
2. Debt account is passed in move line while creating the bill
3. Field Rearrangement

18.0.0.8 (22-July-2026) **DB
==========================================================

1. Account Import and Export For Debt Schedule,Payment Request and Disbursement Schedule Staging Models
2. Implemented automatic account mapping from ebt schedule and commitment/encumbrance reversal creation during Vendor Bill posting.

18.0.0.9 (29-July-2026) **DB
==========================================================

1. Hide the Template Download Menu
2. Add Export and Import Data option under Action for all the staging models
3. Upload File - Add static templates and give an option to download the template from the upload file wizard and import the data

18.0.0.10 (29-July-2026) **DB
==========================================================

1. Send Payment Confirmatiion - Code Updated - changed the code from account payment to account partial reconcilation
2. Allocated Budget Checking while creating the encumbrance after validation of debt schedule - Code updation
3. Allocated Budget checking while importing the data throguh excel template
4. Make fields of all the staging models,readonly for the state not in draft/error

18.0.0.11 (29-July-2026) **DB
==========================================================

1. Replace the templates - with 2027 year 

18.0.0.12 (31-July-2026) **DB
==========================================================

1. Link Schedule ID for each payment request, to show the payment requests on one2many in the debt schedule model
2. Rename the Cron Names
3. Currency Conversion for the amount coming from dmfas and checking the budget accordingly
4. Added a smart button inside the debt schedule to show its encumbrances

18.0.0.13 (04-Aug-2026) **DB
==========================================================

1. Added finance advisor id in the settings to send a notification when the vendor bill is created from payment request
2. Batch wise audit log deletion 

18.0.0.14 (04-Aug-2026) **DB
==========================================================

1. Added currency symbol in debt schedule,payment request and disbursement schedule amounts

18.0.0.15 (04-Aug-2026) **DB
==========================================================

1. Currency conversion Changes
2. Added Partnership type(Lender/Granter) in res.partner

18.0.0.16 (07-Aug-2026) **DB
==========================================================

1. Import Code Changes - Do not allow partial import
2. Added lending agencies(booelean field) in res.partner and mark it as True when vendor is created from lender/granter staging model
3. Rename Supplier to Vendor in Lender/Granter Staging Model
4. Added domain for purchase order vendors to not show the lending agencies

18.0.0.17 (07-Aug-2026) **DB
==========================================================

1. Penalty Encumbrance Creation Changes

18.0.0.18 (10-Aug-2026) **DB
==========================================================

1. Export Data under Action - uncommented the code

18.0.0.19 (14-Aug-2026) **DB
==========================================================

1. Rename the Encumbrance string to commitment
2. Import Data code updated - wont get updated/imported if the record is already validated or processed

18.0.0.20 (14-Aug-2026) **DB
==========================================================

1. Added a fiscal year(char) field in debt schedule model
2. Future year schedules will be imported even budget is not available and will create the commitment during validation

18.0.0.21 (16-Aug-2026) **JA-DB
==========================================================
1. Made commitent amount positive and commitment reversal amount negative

18.0.0.22 (16-Aug-2026) **DB
==========================================================
1. Accoutn with show parent also showin in disbursement schedule

18.0.0.23 (25-Aug-2026) **DB
==========================================================
1. Add additional fields and sequence for payment request staging model for T09  
2. Add chatter for staging models

18.0.0.24 (28-Aug-2026) **DB
==========================================================
1. Rename the staging models

18.0.0.25 (01-Sep-2026) **DB
==========================================================
1. Replace templates without timestamp and import status columns
2. Timestamp value taken from the creation dateof the system
3. Rename the Payment request menu

18.0.0.26 (1-Sep-2026) **210053
==========================================================
1. On the Bill Creation Screen, the system should display the loan type and loan contract reference number that the bill will pay for

18.0.0.27 (9-Sep-2026) **DB
==========================================================
1. Summary Log added for lender/debt schedules and payment request models

18.0.0.28 (15-Sep-2026) **DB
==========================================================
1. Added auth ="jwt_ifmis" for all the api routes

18.0.0.29 (24-Sep-2026) **DB
==========================================================
1. Replaced audit.log.entry with audit.log common model

18.0.0.30 (25-Sep-2026) **AK-ZB
==========================================================
1. Added Debit Note checks to prevent obligation creation during Debit Note confirmation and payment processing.

18.0.0.31 (28-Sep-2026) **DB
==========================================================
1. Changed Commitment creation when deposit notification arrives
2. Added overdue days in payment request model
3. Deposit amount conversion added
4. Source of fund mappped during commitment creation

18.0.0.32 (29-Sep-2026) **DB
==========================================================
1. Changed the import order in the wizard

18.0.0.33 (01-Oct-2026) **DB
==========================================================
1. Commitment duplicate creation removed and linked debt schedule to reversal commitment entry

18.0.0.34 (01-Oct-2026) **DB
==========================================================
1. payment request smart button in debt schedule, bank mapping in payment request

18.0.0.35 (23-Oct-2026) **DB
==========================================================
1. Loan repayment bill notification to the users(DG,DNT,SBD)

18.0.0.36 (28-Oct-2026) **DB
==========================================================
1. help added for currency and country
2. Added borrowing duration and supporting document(many2many) in loan repayment bill mmodel

18.0.0.37 (04-Nov-2026) **DB
==========================================================
1. new menu for lending agencies under integration menu

18.0.0.38 (06-Nov-2026) **DB
==========================================================
1. picking la details from master data in det loan repayment bill
2. date valid from and to in lender/granter master table and paasing while creating the lendign agencies
3.partnership type(la type) in res.partner form

18.0.0.39 (12-Oct-2026) **DB
==========================================================
1. Upload menu for technical and pdmd users only

18.0.0.40 (18-Nov-2026) **DB
==========================================================
1. Public Debt report

18.0.0.41 (23-Nov-2026) **DB
==========================================================
1.Loan Master Table
2.Vendor bill created in ppending approval instead of draft from loan repayment bill
3.Created the lending agencies as company while creating from lender/granter table
4.Add a column tin in the lender/granter import sheet 
5.Error if no deposit bank acnt exists

18.0.0.42 (24-Nov-2026) **DB
==========================================================
1.Added source of fields in staging models and loan table,loanid in vendor bill and list view changes in staging models

18.0.0.43 (25-Nov-2026) **DB
==========================================================
1.Loan Master table related changes
2.csv support for upload

18.0.0.44 (25-Nov-2026) **DB
==========================================================
1.Smart button for deposit notification, outstaning interest bal calculation,show org amount in commitment list view, loan disbursed when while amt is deposited

18.0.0.45 (26-Nov-2026) **DB
==========================================================
1.Public Debt Report - Fetch from loan master 

18.0.0.46 (02-Dec-2026) **DB
==========================================================
1.staging model id as bold title
2.segments- dynamic mapping while creating analytic lines