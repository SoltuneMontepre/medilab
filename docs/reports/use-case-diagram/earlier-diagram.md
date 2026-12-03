# Use cases of the earlier diagram

What became of each use case of the [earlier use case diagram](https://github.com/SoltuneMontepre/medilab-past/blob/85bacc07fe11d10d0ae3ba9ac3386a842c85c990/docs/diagrams/use-case/medilab-use-case.drawio), the Medilab page drawn from the Visual Paradigm model, in the [use case diagram](readme.md) drawn from the functional documents. The earlier diagram had 230 use cases and this one has 204.

- **Replaced:** a use case of this diagram covers it, under the name and actor the documents give. 197 use cases.
- **Removed:** the documents have no requirement for it, so nothing replaces it. 33 use cases.

Most of the difference comes from the earlier diagram drawing each create, edit, view and delete action as a use case of its own, where the documents have one user story for managing a record.

## Actors

| Earlier actor | Actor now |
| --- | --- |
| User | Internal User for staff, Customer for customers |
| User (Internal) | Internal User |
| Sales | Sales |
| Head of Sales | Head of Sales |
| System Handler | System |
| Admin | Administrator |
| Customer | Customer |
| Sample Collector | Sample Delivery Staff |
| Accountant | Accountant |
| Lab Head | Lab Head |
| QC | None: the catalog went to the Administrator, the audit trail to the Administrator and the retention reminders to the System |
| Lab Department Head | Head of Department |
| Lab Technician | Tester |

The earlier diagram had the chain Lab Head → QC → Lab Department Head → Lab Technician. This diagram draws a generalization only where the documents let one actor do everything another does: the [Lab Head](../../functional/laboratory_module/features/lab-head.md) has every feature of the Head of Department, in every department, the Head of Department has every feature of the Tester, and the Head of Sales edits and acts on every order of Sales. QC is no longer an actor, so the chain is now Lab Head → Head of Department → Tester.

## Summary

| Earlier actor | Use cases | Replaced | Removed |
| --- | --- | --- | --- |
| User | 15 | 5 | 10 |
| User (Internal) | 10 | 8 | 2 |
| Sales | 34 | 31 | 3 |
| Sales and Accountant | 9 | 9 | 0 |
| Head of Sales | 9 | 7 | 2 |
| System Handler | 1 | 1 | 0 |
| Admin | 27 | 21 | 6 |
| Customer | 16 | 16 | 0 |
| Sample Collector | 8 | 6 | 2 |
| Accountant | 5 | 4 | 1 |
| Lab Head | 24 | 24 | 0 |
| QC | 35 | 30 | 5 |
| Lab Department Head | 20 | 20 | 0 |
| Lab Technician | 17 | 15 | 2 |

## Replaced

| Earlier actor | Earlier use case | Now | Note |
| --- | --- | --- | --- |
| User | Login | Register and Log In (US-C01) | Customers only; no story covers the sign-in of staff. |
| User | Manage Personal Profile | Update Profile (US-C03) | Customers only; the administrator records the staff's details (US-AD13). |
| User | Edit Personal Infomation (part of Manage Personal Profile) | Update Profile (US-C03) |  |
| User | Reset Password | Reset Password (US-C04) | Customers only; administrators set the staff's passwords. |
| User | Set Notification Preference | Set Notification Preferences, Choose Notification Channels (US-C07) |  |
| User (Internal) | Chat internally | Chat in Conversations |  |
| User (Internal) | Direct Discussion (part of Chat internally) | Chat in Conversations |  |
| User (Internal) | Group Discussion (part of Chat internally) | Chat in Conversations |  |
| User (Internal) | Configure File-Sync Devices | Sync Laboratory Folders (US-T23), Revoke Synced Devices (US-AD29) |  |
| User (Internal) | Register Device (part of Configure File-Sync Devices) | Sync Laboratory Folders (US-T23) | A computer signs in once when its folder is synced. |
| User (Internal) | Remove Device (part of Configure File-Sync Devices) | Revoke Synced Devices (US-AD29) | The administrator revokes a device. |
| User (Internal) | Revoke All Devices (part of Configure File-Sync Devices) | Revoke Synced Devices (US-AD29) | The administrator revokes a device. |
| User (Internal) | Retract Authorized Signature | Withdraw Own Signature | A signer withdraws their own signature until the document's process is completed (SH-07). |
| Sales | Manage Customers | Manage Customer Profiles (US-S03) |  |
| Sales | Create Customer (part of Manage Customers) | Manage Customer Profiles (US-S03) |  |
| Sales | Delete Customer (part of Manage Customers) | Manage Customer Profiles (US-S03) |  |
| Sales | Edit Customer (part of Manage Customers) | Manage Customer Profiles (US-S03) |  |
| Sales | View Customer (part of Manage Customers) | Manage Customer Profiles (US-S03) |  |
| Sales | Manage Discount | Apply Discount (US-S06) | A discount is a price adjustment on a quotation, not a record of its own. |
| Sales | Apply Discount (part of Manage Discount) | Apply Discount (US-S06) |  |
| Sales | Delete Discount (part of Manage Discount) | Apply Discount (US-S06) |  |
| Sales | Update Discount (part of Manage Discount) | Apply Discount (US-S06) |  |
| Sales | VIew Discount (part of Manage Discount) | Apply Discount (US-S06) |  |
| Sales | Manage Quotation | Manage Quotations |  |
| Sales | Cancel Quotation (part of Manage Quotation) | Cancel Order (US-S17) |  |
| Sales | Create Quotation (part of Manage Quotation) | Prepare Quotation (US-S05) |  |
| Sales | Edit Quotation (part of Manage Quotation) | Revise Quotation (US-S08) |  |
| Sales | View Quotation (part of Manage Quotation) | View Quotation Status (US-S10) |  |
| Sales | Manage Sale Order | Manage Orders and Customers, Confirm Orders |  |
| Sales | Change Sale Order Status (part of Manage Sale Order) | Confirm Order (US-S12), Cancel Order (US-S17) |  |
| Sales | Create Sale Order (part of Manage Sale Order) | Order for a Customer (US-S02) |  |
| Sales | Edit Sale Order (part of Manage Sale Order) | Prepare Quotation (US-S05), Revise Quotation (US-S08) |  |
| Sales | Track Sale Order Testing Status (part of Manage Sale Order) | Track Order Progress (US-S18) |  |
| Sales | View Sale Order (part of Manage Sale Order) | Claim Submitted Orders (US-S01), Track Order Progress (US-S18) |  |
| Sales | Manage Sale Order Template | Order from Template (US-S09), Recover Mismatched Templates |  |
| Sales | Create Order Template (part of Manage Sale Order Template) | Order from Template (US-S09) |  |
| Sales | Create Sale Order From Template (part of Manage Sale Order Template) | Order from Template (US-S09) |  |
| Sales | Delete Order Template (part of Manage Sale Order Template) | Order from Template (US-S09) |  |
| Sales | Edit Order Template (part of Manage Sale Order Template) | Order from Template (US-S09) |  |
| Sales | View Order Template (part of Manage Sale Order Template) | Order from Template (US-S09) |  |
| Sales | Manage Sample Pickup Schedule | Start Sample Collection (US-S15) |  |
| Sales | Edit Sample Pickup Schedule (part of Manage Sample Pickup Schedule) | View Collection Tasks (US-SD01) | The staff member who claims the collection task plans its time. |
| Sales | Schedule Sample Pickup (part of Manage Sample Pickup Schedule) | Start Sample Collection (US-S15) |  |
| Sales | View Sample Pickup Schedule (part of Manage Sample Pickup Schedule) | View Collection Tasks (US-SD01), View Schedules |  |
| Sales and Accountant | Manage Invoices | Manage Invoices | Only the accountant manages invoices; sales creates an invoice from a confirmed order (US-S25). |
| Sales and Accountant | Download Invoice (part of Manage Invoices) | Send and Download Invoices (US-A04) |  |
| Sales and Accountant | Send Invoice To Customer (part of Manage Invoices) | Send and Download Invoices (US-A04) |  |
| Sales and Accountant | View Invoice (part of Manage Invoices) | View Invoices (US-A01) |  |
| Sales and Accountant | Manage Receipts | Issue Payment Receipts (US-A10) |  |
| Sales and Accountant | Download Receipt (part of Manage Receipts) | Issue Payment Receipts (US-A10) |  |
| Sales and Accountant | Print Receipt (part of Manage Receipts) | Issue Payment Receipts (US-A10) |  |
| Sales and Accountant | Send Receipt Via Email (part of Manage Receipts) | Issue Payment Receipts (US-A10) |  |
| Sales and Accountant | View Receipt (part of Manage Receipts) | Issue Payment Receipts (US-A10) |  |
| Head of Sales | Approve Exceeded Limit Discount | Approve Quotation Above Threshold | The threshold covers the discount and the total. |
| Head of Sales | Assign/Reassign Quotation | Claim Submitted Orders (US-S01) | A salesperson claims an order from the queue; nobody assigns it. |
| Head of Sales | Generate Sales Report | View Pipeline and Performance (US-S19) | The Head of Sales sees every salesperson's figures. |
| Head of Sales | Manage customer portal access | Invite and Deduplicate Customers (US-S04) |  |
| Head of Sales | Edit Customer Account (part of Manage customer portal access) | Manage Customer Profiles (US-S03) |  |
| Head of Sales | Grant Customer Account (part of Manage customer portal access) | Invite and Deduplicate Customers (US-S04) |  |
| Head of Sales | Reset Customer Account Password (part of Manage customer portal access) | Reset Password (US-C04) | The customer resets their password. |
| System Handler | Notify Overdue Items | Remind of Overdue Invoices (US-A12), Warn of Deadline Risk (US-T20) |  |
| Admin | Configure System Parameters | Configure Settings |  |
| Admin | Manage File-Sync Folders | Administer Laboratory Files |  |
| Admin | Create Folder (part of Manage File-Sync Folders) | Create Sample Folders (US-HD15) | The head of department creates the folders of a sample. |
| Admin | Disable File-Sync Folders (part of Manage File-Sync Folders) | Administer Folders (US-AD30) |  |
| Admin | Reassign Folder Owner (part of Manage File-Sync Folders) | Administer Folders (US-AD30) |  |
| Admin | Manage Role Permissions | Manage Roles and Permissions (US-AD15) |  |
| Admin | Add Role to User (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | Add User to Group (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | Create Permission Group (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | Grant Permission (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | Remove Role from User (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | Remove User From Group (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | Revoke Permission (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | View Group's Permission (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | View Group's Users (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | View User's Permissions (part of Manage Role Permissions) | Manage Roles and Permissions (US-AD15) |  |
| Admin | Manage User Accounts | Manage Departments and People (US-AD13) | A person is recorded with their login account. |
| Admin | Create Account (part of Manage User Accounts) | Manage Departments and People (US-AD13) |  |
| Admin | Delete Account (part of Manage User Accounts) | Manage Departments and People (US-AD13) |  |
| Admin | Edit Account (part of Manage User Accounts) | Manage Departments and People (US-AD13) |  |
| Admin | View Account (part of Manage User Accounts) | Manage Departments and People (US-AD13) |  |
| Customer | Make Payment | Handle Quotations and Payments |  |
| Customer | Pay fixed amount monthly (part of Make Payment) | Pay Invoice Online (US-C17) | The customer pays in full or in part; there is no monthly plan. |
| Customer | Pay full amount (part of Make Payment) | Accept by Paying Advance (US-C14), Pay Invoice Online (US-C17) |  |
| Customer | Pay percentage amount monthly (part of Make Payment) | Pay Invoice Online (US-C17) | The customer pays in full or in part; there is no monthly plan. |
| Customer | Manage Customer Test Request | Place Orders |  |
| Customer | Cancel Customer Order (part of Manage Customer Test Request) | Cancel Unconfirmed Order (US-C11), Request Order Cancellation (US-C12) |  |
| Customer | Create Customer Order (part of Manage Customer Test Request) | Place Order (US-C08) |  |
| Customer | Track Testing Status (part of Manage Customer Test Request) | Track Orders (US-C18) |  |
| Customer | Manage Past Payments | View Account (US-C02), Download Invoices (US-C16) |  |
| Customer | Download Paid Receipt (part of Manage Past Payments) | Download Invoices (US-C16) | The receipt reaches the customer as a notice (Issue Payment Receipts). |
| Customer | View Paid Receipt (part of Manage Past Payments) | Download Invoices (US-C16) | The receipt reaches the customer as a notice (Issue Payment Receipts). |
| Customer | View transaction history (part of Manage Past Payments) | View Account (US-C02) | The account shows the order history. |
| Customer | Manage Personal Test Result | Track Orders and Results |  |
| Customer | Download Testing Result (part of Manage Personal Test Result) | Download Test Results (US-C19) |  |
| Customer | View Testing Result (part of Manage Personal Test Result) | Download Test Results (US-C19) |  |
| Customer | Respond to Quotation | Accept by Paying Advance (US-C14), Decline Quotation (US-C15) |  |
| Sample Collector | Manage Sample Collection Schedule | Collect Samples |  |
| Sample Collector | View Sample Collection Schedule (part of Manage Sample Collection Schedule) | View Collection Tasks (US-SD01) |  |
| Sample Collector | Manage Sample Pickup Tasks | Collect Samples |  |
| Sample Collector | Change Sample Pickup Status (part of Manage Sample Pickup Tasks) | Complete Collection (US-SD03) |  |
| Sample Collector | Log Received Sample Count (part of Manage Sample Pickup Tasks) | Record Customer Handover (US-SD05) |  |
| Sample Collector | Pickup Sample Pickup Tasks (part of Manage Sample Pickup Tasks) | View Collection Tasks (US-SD01) |  |
| Accountant | Manage Customer Payments | Manage Payments |  |
| Accountant | Reconcile Payments (part of Manage Customer Payments) | Reconcile Daily Payments (US-A13) |  |
| Accountant | Register Payment (part of Manage Customer Payments) | Record Offline Payment (US-A07) |  |
| Accountant | Track Unpaid Balances | View Financial Reports (US-A14), View Payment Status (US-A11) | The outstanding amounts report and the payment status of each order. |
| Lab Head | Manage COA | Manage Test Reports | The certificate of analysis is the test report. |
| Lab Head | Release CoA (part of Manage COA) | Sign or Reject Test Report (US-LH02) |  |
| Lab Head | Review COA (part of Manage COA) | Sign or Reject Test Report (US-LH02) |  |
| Lab Head | View Issued CoA Records (part of Manage COA) | Manage Test Reports |  |
| Lab Head | Manage Product | Organise Sample Types (US-AD03) | What is tested is a sample type in a tree, such as Cabbage under Vegetables; a product is now an Odoo sales item. |
| Lab Head | Create Product (part of Manage Product) | Organise Sample Types (US-AD03) |  |
| Lab Head | Delete Product (part of Manage Product) | Organise Sample Types (US-AD03) |  |
| Lab Head | Edit Product (part of Manage Product) | Organise Sample Types (US-AD03) |  |
| Lab Head | View Product (part of Manage Product) | Organise Sample Types (US-AD03) |  |
| Lab Head | Manage Product Group | Organise Sample Types (US-AD03) | A product group is a broader sample type. |
| Lab Head | Create Product Group (part of Manage Product Group) | Organise Sample Types (US-AD03) |  |
| Lab Head | Delete Product Group (part of Manage Product Group) | Organise Sample Types (US-AD03) |  |
| Lab Head | Edit Product Group (part of Manage Product Group) | Organise Sample Types (US-AD03) |  |
| Lab Head | View Product Group (part of Manage Product Group) | Organise Sample Types (US-AD03) |  |
| Lab Head | Manage Sample Type | Manage Testing Master Data (US-AD01), Organise Sample Types (US-AD03) | The administrator manages the catalog. |
| Lab Head | Create Sample Type (part of Manage Sample Type) | Manage Testing Master Data (US-AD01) |  |
| Lab Head | Delete Sample Type (part of Manage Sample Type) | Delete or Archive Master Data (US-AD06) |  |
| Lab Head | Edit Sample Type (part of Manage Sample Type) | Manage Testing Master Data (US-AD01) |  |
| Lab Head | Update Sample Type (part of Manage Sample Type) | Manage Testing Master Data (US-AD01) |  |
| Lab Head | Manage Unit of Measurement | Manage Testing Master Data (US-AD01) | The administrator manages the catalog. |
| Lab Head | Create Unit of Measurementz (part of Manage Unit of Measurement) | Manage Testing Master Data (US-AD01) |  |
| Lab Head | Delete Unit of Measurement (part of Manage Unit of Measurement) | Delete or Archive Master Data (US-AD06) |  |
| Lab Head | Update Unit of Measurement (part of Manage Unit of Measurement) | Manage Testing Master Data (US-AD01) |  |
| Lab Head | View Unit Of Measurement (part of Manage Unit of Measurement) | Manage Testing Master Data (US-AD01) |  |
| QC | Configure Comparison Standards | Manage Regulations (US-AD07) | The administrator manages regulations and their limits. |
| QC | Archive Specification (part of Configure Comparison Standards) | Delete or Archive Master Data (US-AD06) |  |
| QC | Set Expiration Date (part of Configure Comparison Standards) | Manage Regulations (US-AD07) | A regulation has validity dates. |
| QC | Update Comparison Standards Threshold (Versioning) (part of Configure Comparison Standards) | Manage Regulations (US-AD07) |  |
| QC | Upload Certification/Training Records (part of Configure Comparison Standards) | Record Accreditation Certificates (US-AD28) | Accreditation certificates only; the documents have no training records. |
| QC | View Comparison Standards (part of Configure Comparison Standards) | Manage Regulations (US-AD07) |  |
| QC | Configure Testing Methods | Manage Testing Master Data (US-AD01) |  |
| QC | Create Testing Method (part of Configure Testing Methods) | Manage Testing Master Data (US-AD01), Record Accreditation Certificates (US-AD28) | Methods are also created from an accreditation certificate. |
| QC | Delete Testing Method (part of Configure Testing Methods) | Delete or Archive Master Data (US-AD06) |  |
| QC | Update Testing Method (Versioning) (part of Configure Testing Methods) | Manage Testing Master Data (US-AD01) |  |
| QC | Manage Compliance Record | View Audit Trail |  |
| QC | Search Sample History (part of Manage Compliance Record) | View Audit Trail | The audit trail records every change of a sample. |
| QC | View Audit Trail (part of Manage Compliance Record) | View Audit Trail |  |
| QC | View Compliance Records (part of Manage Compliance Record) | View Audit Trail |  |
| QC | View User Activity Logs (part of Manage Compliance Record) | View Audit Trail |  |
| QC | Manage Parameter Category | Manage Testing Master Data (US-AD01), Organise Parameter Groups (US-AD02) | A parameter category is a parameter group. |
| QC | Create Parameter Category (part of Manage Parameter Category) | Manage Testing Master Data (US-AD01) |  |
| QC | Delete Parameter Category (part of Manage Parameter Category) | Delete or Archive Master Data (US-AD06) |  |
| QC | Edit Parameter Category (part of Manage Parameter Category) | Manage Testing Master Data (US-AD01) |  |
| QC | View Parameter Category (part of Manage Parameter Category) | Manage Testing Master Data (US-AD01) |  |
| QC | Manage Test Parameter | Manage Testing Master Data (US-AD01), Define Ways of Testing (US-AD04) |  |
| QC | Create Test Parameter (part of Manage Test Parameter) | Manage Testing Master Data (US-AD01) |  |
| QC | Delete Test Parameter (part of Manage Test Parameter) | Delete or Archive Master Data (US-AD06) |  |
| QC | Edit Test Parameter (part of Manage Test Parameter) | Manage Testing Master Data (US-AD01) |  |
| QC | View Test Parameter (part of Manage Test Parameter) | Manage Testing Master Data (US-AD01) |  |
| QC | Sample Management | Receive Samples |  |
| QC | Create Sample (part of Sample Management) | Prepare Quotation (US-S05), Record Sample Receipt (US-SD09) | Sales groups the parameters into samples on the quotation; sample delivery staff record their receipt. |
| QC | Dispose Sample (part of Sample Management) | Dispose of Samples (US-T10) |  |
| QC | Track sample expiration (part of Sample Management) | Remind of Retention End |  |
| QC | View Sample (part of Sample Management) | View Expected Samples (US-SD07) |  |
| Lab Department Head | Manage File-Sync Folder Members | Share Owned Folders (US-T28), Administer Folders (US-AD30) |  |
| Lab Department Head | Add Read-only Member (part of Manage File-Sync Folder Members) | Share Owned Folders (US-T28), Administer Folders (US-AD30) |  |
| Lab Department Head | Add Write Member (part of Manage File-Sync Folder Members) | Share Owned Folders (US-T28), Administer Folders (US-AD30) |  |
| Lab Department Head | Allow Read-only to Write (part of Manage File-Sync Folder Members) | Share Owned Folders (US-T28), Administer Folders (US-AD30) |  |
| Lab Department Head | Remove member from folder (part of Manage File-Sync Folder Members) | Share Owned Folders (US-T28), Administer Folders (US-AD30) |  |
| Lab Department Head | Manage Subcontractors | Manage Subcontractors (US-AD12) | The administrator manages subcontractors. |
| Lab Department Head | Create Subcontractor (part of Manage Subcontractors) | Manage Subcontractors (US-AD12) |  |
| Lab Department Head | Delete Subcontractor (part of Manage Subcontractors) | Manage Subcontractors (US-AD12) |  |
| Lab Department Head | Edit Subcontractor (part of Manage Subcontractors) | Manage Subcontractors (US-AD12) |  |
| Lab Department Head | View Subcontractor (part of Manage Subcontractors) | Manage Subcontractors (US-AD12) |  |
| Lab Department Head | Manage Task Allocation | Manage Work and Schedule |  |
| Lab Department Head | Allocate Sample (part of Manage Task Allocation) | Assign Testing Tasks (US-HD02, US-LH07) |  |
| Lab Department Head | Allocate Test Method (part of Manage Task Allocation) | Assign Testing Tasks (US-HD02, US-LH07) |  |
| Lab Department Head | Outsource to Subcontractor (part of Manage Task Allocation) | Dispatch Suggested Tests (US-HD10), Outsource Test Directly (US-HD13) |  |
| Lab Department Head | Reallocate Sample (part of Manage Task Allocation) | Assign Testing Tasks (US-HD02, US-LH07) |  |
| Lab Department Head | Reallocate Test Method (part of Manage Task Allocation) | Assign Testing Tasks (US-HD02, US-LH07) |  |
| Lab Department Head | View Outsourced Tasks (part of Manage Task Allocation) | Manage Outsourcing |  |
| Lab Department Head | View Overdue Tasks (part of Manage Task Allocation) | View At-Risk Tests (US-HD14) |  |
| Lab Department Head | View Task Allocations (part of Manage Task Allocation) | View Department Queue (US-HD01) |  |
| Lab Department Head | Review Test Results | Approve or Reject Results (US-HD08) |  |
| Lab Technician | Log Collection Conditions | Record Sample Receipt (US-SD09), Record Customer Handover (US-SD05) | Sample delivery staff record the condition at collection and at receipt. |
| Lab Technician | Manage File-Sync Test Documents | Work with Laboratory Files |  |
| Lab Technician | Revert Document Versioning (part of Manage File-Sync Test Documents) | Restore File Version (US-T24) |  |
| Lab Technician | Update Testing Documents (part of Manage File-Sync Test Documents) | Sync Laboratory Folders (US-T23), Co-edit Office Files (US-T26) |  |
| Lab Technician | Upload Testing Documents (part of Manage File-Sync Test Documents) | Sync Laboratory Folders (US-T23) |  |
| Lab Technician | Manage Sample Receival | Receive Samples | Sample delivery staff receive samples. |
| Lab Technician | Create Sample Record (part of Manage Sample Receival) | Record Sample Receipt (US-SD09) |  |
| Lab Technician | Print Sample Labels (part of Manage Sample Receival) | Print Sample Labels (US-SD08) |  |
| Lab Technician | Scan Sample QR (part of Manage Sample Receival) | Receive Handed-Over Sample (US-HD06) | The department scans the sample's label when it receives the sample. |
| Lab Technician | Track Retention Period (part of Manage Sample Receival) | Remind of Retention End |  |
| Lab Technician | Manage Testing Tasks | Plan Testing Work |  |
| Lab Technician | Claim Task (part of Manage Testing Tasks) | View and Claim Testing Tasks (US-T01, US-LH08) |  |
| Lab Technician | View Assigned Tasks (part of Manage Testing Tasks) | View and Claim Testing Tasks (US-T01, US-LH08) |  |
| Lab Technician | View Unclaimed Tasks (part of Manage Testing Tasks) | View and Claim Testing Tasks (US-T01, US-LH08) |  |
| Lab Technician | Submit Test Results | Send and Sign Result (US-T07) |  |

## Removed

| Earlier actor | Earlier use case | Reason |
| --- | --- | --- |
| User | Logout | No story covers signing out. |
| User | Manage Digital Signature | Nobody keeps a personal signature: signing is an action of the logged-in user, and documents are digitally signed with the laboratory's certificate (SH-04). |
| User | Remove Digital Signature (part of Manage Digital Signature) | Nobody keeps a personal signature (SH-04). |
| User | Set Digital Signature (part of Manage Digital Signature) | Nobody keeps a personal signature (SH-04). |
| User | Remove Personal Profile Picture (part of Manage Personal Profile) | The documents have no profile picture; a customer manages its company logo (US-C06). |
| User | Set Personal Profile Picture (part of Manage Personal Profile) | The documents have no profile picture; a customer manages its company logo (US-C06). |
| User | Set appearance status (part of Manage Personal Profile) | The documents have no presence status. |
| User | Receive Notification | Receiving a notification is the outcome of other use cases (SH-11), not a goal of its own. |
| User | Receive Email Notification (part of Receive Notification) | Receiving a notification is the outcome of other use cases (SH-11). |
| User | Receive In-app Notification (part of Receive Notification) | Receiving a notification is the outcome of other use cases (SH-11). |
| User (Internal) | Schedule Activity/Reminder | Only people with the task permission create tasks by hand (SH-10). |
| User (Internal) | Send Email from Template | No story sends an email from a template; administrators keep the templates. |
| Sales | Request Sale Order Approval (part of Manage Sale Order) | A confirmed order needs no approval; the only approval is a quotation above the thresholds. |
| Sales | Delete Sample Pickup Schedule (part of Manage Sample Pickup Schedule) | Nobody deletes a collection: its task is cancelled with its order. |
| Sales | View Available Sample Collectors (part of Manage Sample Pickup Schedule) | Nobody chooses a collector: the collection task waits in a shared queue that sample delivery staff claim from. |
| Head of Sales | Revoke Customer Account (part of Manage customer portal access) | Who revokes the portal account of a person who leaves the customer is not decided (questions/ecommerce.md). |
| Head of Sales | Review Sale Order | A confirmed order needs no approval; the only approval is a quotation above the thresholds. |
| Admin | Manage Tenant | The documents have no tenants. |
| Admin | Create Tenant (part of Manage Tenant) | The documents have no tenants. |
| Admin | Delete Tenant (part of Manage Tenant) | The documents have no tenants. |
| Admin | Edit Tenant Profile (part of Manage Tenant) | The documents have no tenants. |
| Admin | View Tenant (part of Manage Tenant) | The documents have no tenants. |
| Admin | View Admin Dashboard | The documents have no administrator dashboard. |
| Sample Collector | Remove Busy Schedule (part of Manage Sample Collection Schedule) | No story marks a person busy; a person's schedule is their calendar (SH-11). |
| Sample Collector | Set Busy Schedule (part of Manage Sample Collection Schedule) | No story marks a person busy; a person's schedule is their calendar (SH-11). |
| Accountant | Amend Payments (part of Manage Customer Payments) | No story amends a payment: the accountant confirms or rejects the payments sales recorded (US-A08), and a posted invoice is corrected by an adjustment invoice. |
| QC | Upload Testing Document (part of Configure Testing Methods) | No document is attached to a testing method; its steps are entered with Define Method Steps (US-AD26). |
| QC | Export for Regulatory Inspection (part of Manage Compliance Record) | The documents have no export for inspections. |
| QC | Update Training Status (part of Manage Compliance Record) | The documents have no training records. |
| QC | Review test parameter (part of Manage Test Parameter) | No story reviews a test parameter. |
| QC | Edit Sample (part of Sample Management) | No story edits a sample: its data comes from the quotation and its receipt. |
| Lab Technician | Register Retained Sample (part of Manage Sample Receival) | Nobody registers a retained sample: whether a sample is kept, and for how long, follows its sample type. |
| Lab Technician | Update Testing Task Status (part of Manage Testing Tasks) | Nobody sets a task's status: a testing task is done when its result is submitted (SH-10). |

## Related documents

- [Use case diagram](readme.md)
- [Functional documents](../../functional/index.md)
- [Shared requirements](../../functional/shared.md)
