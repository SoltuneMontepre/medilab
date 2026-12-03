# Class diagrams

The class diagrams of the detailed design in the capstone report, one per design area. Each class is a model of the system, with the fields and actions that matter to its design area.

## Reading a diagram

- A box is a class: its name, then its fields, then its actions.
- A line with a filled diamond joins a whole to its parts; the parts do not exist without the whole.
- A line with an open arrow points from a class to the class it refers to.
- The numbers at the ends of a line say how many of each take part.

## Files

- [drawio](drawio): each diagram as a draw.io file. These are what the pictures are made from.
- [final](final): the picture of each diagram, named with its figure number in the report.
- [build.mjs](build.mjs): the script that writes the pictures, and a first layout of a diagram.

## Changing a diagram

Open its file in `drawio` with draw.io desktop and change it there, then write the pictures from this folder:

```bash
node build.mjs
```

The build needs Node.js and draw.io desktop, whose path `DRAWIO` can give. The diagrams follow the layout rules of the [state diagrams](../state-diagram/readme.md#how-the-diagrams-are-laid-out).

## Starting a diagram from its classes

The Mermaid blocks below list the classes and relations of each diagram. With `--drawio`, the build lays each block out with the ELK layout library and writes it as a draw.io file to finish by hand. This replaces every file in `drawio`, so use it only for a new diagram, on a copy of this folder or with the hand-made files committed first:

```bash
node build.mjs --drawio
```

It needs npm as well, which fetches the ELK layout library on the first run.

## Figure 4.3.1.1 Quotation and order management

![Figure 4.3.1.1 Quotation and order management](<final/Figure 4.3.1.1 Quotation and order management.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class SaleOrder {
        +source: Selection
        +order_status: Selection
        +submitted_at: Datetime
        +claimed_at: Datetime
        +advance_mode: Selection
        +payment_deadline: Datetime
        +action_submit()
        +action_claim()
        +action_send_quotation()
        +action_revise_quotation()
        +action_confirm_order()
        +action_request_cancellation()
    }
    class OrderSample {
        +physical_state: Selection
        +regulation_notice: Char
        +sequence: Integer
    }
    class SaleOrderLine {
        +expected_sample_count: Integer
        +turnaround_days: Integer
        +accreditation: Selection
        +manual_price: Boolean
    }
    class Quotation {
        +code: Char
        +revision: Integer
        +status: Selection
        +sent_at: Datetime
        +amount_total: Monetary
        +decline_reason: Text
        +action_send()
        +action_accept()
        +action_decline()
    }
    class PaymentRequest {
        +kind: Selection
        +amount: Monetary
        +verified_amount: Monetary
        +deadline: Datetime
        +state: Selection
    }
    class CancellationRequest {
        +reason: Text
        +status: Selection
        +decided_at: Datetime
        +reply: Text
        +action_accept()
        +action_decline()
        +action_withdraw()
    }
    class TestRequest {
        +code: Char
        +status: Selection
        +committed_date: Date
        +action_confirm()
    }
    SaleOrder "1" *-- "0..*" Quotation : quoted by
    SaleOrder "1" *-- "1..*" OrderSample : contains
    SaleOrder "1" *-- "0..*" CancellationRequest : cancelled by
    SaleOrder "1" --> "0..1" TestRequest : creates
    Quotation "1" --> "0..*" PaymentRequest : requests
    OrderSample "1" *-- "1..*" SaleOrderLine : tested for
```

## Figure 4.3.2.1 Invoicing and payment collection

![Figure 4.3.2.1 Invoicing and payment collection](<final/Figure 4.3.2.1 Invoicing and payment collection.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class SaleOrder {
        +payment_status: Selection
        +pending_amount: Monetary
        +balance_due: Selection
        +action_record_collection()
    }
    class PaymentRequest {
        +kind: Selection
        +amount: Monetary
        +verified_amount: Monetary
        +remaining_amount: Monetary
        +deadline: Datetime
        +state: Selection
    }
    class AccountMove {
        +invoice_kind: Selection
        +amount_owed: Monetary
        +is_overdue: Boolean
        +sent_at: Datetime
        +action_post()
        +action_send_invoice()
        +action_adjust()
    }
    class AccountPayment {
        +method: Selection
        +received_at: Datetime
        +collection_review: Selection
        +rejection_reason: Text
        +action_post()
        +action_reject_payment()
    }
    class PaymentTransaction {
        +payos_bank_reference: Char
        +payos_requested_amount: Monetary
        +payos_transferred_at: Datetime
        +payos_settlement: Selection
        +action_payos_checkout()
    }
    class ReconciliationDay {
        +day: Date
        +status: Selection
        +transfer_total: Monetary
        +payment_total: Monetary
        +difference_total: Monetary
        +locked_at: Datetime
        +action_post_missing_payments()
        +action_lock()
    }
    SaleOrder "1" *-- "0..*" PaymentRequest : owes
    PaymentRequest "1" --> "0..*" AccountMove : invoiced by
    PaymentRequest "1" --> "0..*" AccountPayment : paid by
    PaymentRequest "1" --> "0..*" PaymentTransaction : paid online by
    ReconciliationDay "0..*" --> "0..*" PaymentTransaction : reconciles
```

## Figure 4.3.3.1 Sample reception, custody and retention

![Figure 4.3.3.1 Sample reception, custody and retention](<final/Figure 4.3.3.1 Sample reception, custody and retention.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class TestRequest {
        +code: Char
        +status: Selection
        +request_date: Date
        +committed_date: Date
        +action_confirm()
        +action_print_labels()
    }
    class HandoverRecord {
        +code: Char
        +status: Selection
        +handed_over_at: Datetime
        +handed_over_by_name: Char
        +signed_at: Datetime
        +action_sign()
    }
    class HandoverRecordSample {
        +expected_count: Integer
        +actual_count: Integer
        +extra_count: Integer
        +missing_count: Integer
        +condition: Selection
    }
    class Sample {
        +code: Char
        +status: Selection
        +condition: Selection
        +received_at: Datetime
        +received_quantity: Char
        +storage_location: Char
        +retained_until: Date
        +action_receive()
        +action_request_recollection()
        +action_dispose()
    }
    class SampleHandover {
        +received_at: Datetime
    }
    class SampleTest {
        +status: Selection
        +quantity: Integer
    }
    TestRequest "1" *-- "0..*" HandoverRecord : documented by
    TestRequest "1" *-- "1..*" Sample : expects
    HandoverRecord "1" *-- "1..*" HandoverRecordSample : lists
    HandoverRecordSample "0..*" --> "1" Sample : records
    Sample "1" *-- "0..*" SampleHandover : handed to a department by
    Sample "1" *-- "1..*" SampleTest : tested by
```

## Figure 4.3.4.1 Testing assignment and scheduling

![Figure 4.3.4.1 Testing assignment and scheduling](<final/Figure 4.3.4.1 Testing assignment and scheduling.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class SampleTest {
        +status: Selection
        +quantity: Integer
        +is_accredited: Boolean
        +outsourcing_suggested: Boolean
        +cancel_reason: Text
        +action_claim_testing_task()
        +action_approve_booking()
        +action_cancel()
    }
    class Task {
        +action: Char
        +status: Selection
        +deadline: Datetime
        +planned_start: Datetime
        +planned_end: Datetime
        +reassign_reason: Text
        +action_claim()
        +action_start()
        +action_done()
    }
    class MachineBooking {
        +starts_at: Datetime
        +ends_at: Datetime
        +status: Selection
        +priority: Selection
        +at_risk: Boolean
        +is_pinned: Boolean
        +action_book()
        +action_approve()
        +action_start()
        +action_done()
        +action_reschedule()
    }
    class TestingMethod {
        +code: Char
        +name: Char
    }
    class Machine {
        +code: Char
        +name: Char
        +status: Selection
        +next_calibration_date: Date
        +next_maintenance_date: Date
    }
    class MachineService {
        +kind: Selection
        +service_date: Date
        +downtime_start: Datetime
        +downtime_end: Datetime
        +next_due_date: Date
    }
    Task "0..*" --> "1" SampleTest : tracks
    SampleTest "1" *-- "0..*" MachineBooking : scheduled as
    MachineBooking "0..*" --> "1" TestingMethod : follows
    MachineBooking "0..*" --> "0..1" Machine : reserves
    Machine "1" *-- "0..*" MachineService : serviced by
```

## Figure 4.3.5.1 Result entry and change request

![Figure 4.3.5.1 Result entry and change request](<final/Figure 4.3.5.1 Result entry and change request.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class SubcontractDispatch {
        +code: Char
        +status: Selection
        +sent_date: Date
        +expected_date: Date
        +received_date: Date
        +action_send()
        +action_receive()
        +action_cancel()
    }
    class SampleTest {
        +status: Selection
        +first_approved_at: Datetime
        +action_enter_result()
    }
    class TestResult {
        +value: Float
        +value_text: Char
        +conclusion: Selection
        +status: Selection
        +entered_at: Datetime
        +limit_min: Float
        +limit_max: Float
        +action_sign()
        +action_withdraw()
    }
    class RegulationLimit {
        +min_value: Float
        +max_value: Float
        +decimals: Integer
        +limit_text: Char
    }
    class Signature {
        +decision: Selection
        +signer_name: Char
        +document_hash: Char
        +reason: Text
        +withdrawn_at: Datetime
    }
    class ChangeRequest {
        +code: Char
        +status: Selection
        +requested_change: Text
        +reason: Text
        +rejection_reason: Text
        +action_reject()
        +action_open_new_version()
    }
    SubcontractDispatch "0..*" --> "1..*" SampleTest : carries
    SampleTest "1" *-- "0..*" TestResult : measured as
    TestResult "0..*" --> "0..1" RegulationLimit : compared with
    TestResult "1" --> "0..*" Signature : signed by
    ChangeRequest "0..*" --> "1" TestResult : corrects
```

## Figure 4.3.6.1 Report preparation and digital signing

![Figure 4.3.6.1 Report preparation and digital signing](<final/Figure 4.3.6.1 Report preparation and digital signing.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class TestRequest {
        +code: Char
        +status: Selection
        +report_language: Selection
        +delivery_method: Selection
    }
    class TestReport {
        +code: Char
        +version: Integer
        +status: Selection
        +language: Selection
        +issued_at: Datetime
        +delivered_at: Datetime
        +action_prepare_pdf()
        +action_reject()
        +action_record_delivery()
        +action_download()
    }
    class TestReportDraft {
        +snapshot: Json
    }
    class TestReportCandidate {
        +status: Selection
        +report_number: Char
        +report_date: Date
        +sha256: Char
        +stamped_sha256: Char
    }
    class ReportTemplateVersion {
        +language: Selection
        +number: Integer
        +state: Selection
        +action_make_available()
    }
    class DigitalSignature {
        +document_version: Integer
        +signed_at: Datetime
        +file_hash: Char
        +action_download()
    }
    class SigningCertificate {
        +name: Char
        +serial_number: Char
        +valid_from: Datetime
        +valid_to: Datetime
        +status: Selection
        +action_refresh()
    }
    TestRequest "1" *-- "0..*" TestReport : reported by
    TestReport "1" *-- "0..*" TestReportDraft : drafted as
    TestReport "1" *-- "0..*" TestReportCandidate : prepared as
    TestReport "1" --> "0..*" DigitalSignature : sealed by
    TestReportCandidate "0..*" --> "1" ReportTemplateVersion : filled from
    DigitalSignature "0..*" --> "1" SigningCertificate : uses
```

## Figure 4.3.7.1 Permissions, document locking and audit trail

![Figure 4.3.7.1 Permissions, document locking and audit trail](<final/Figure 4.3.7.1 Permissions, document locking and audit trail.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class User {
        +login: Char
        +active: Boolean
    }
    class Person {
        +login: Char
        +active: Boolean
        +has_signature: Boolean
    }
    class RoleGrant {
        +date_end: Date
    }
    class Role {
        +code: Char
        +name: Char
    }
    class Permission {
        +code: Char
        +document_model: Selection
        +action: Selection
        +scope: Selection
    }
    class DocumentLock {
        +document_model: Char
        +document_id: Integer
        +kind: Selection
        +status: Selection
        +last_activity_at: Datetime
        +release_reason: Selection
        +action_release()
    }
    class AuditEntry {
        +source: Selection
        +action: Selection
        +document_model: Selection
        +document_id: Integer
        +note: Text
    }
    class AuditChange {
        +field_name: Char
        +old_value: Text
        +new_value: Text
    }
    User "1" --> "0..1" Person : works as
    User "1" --> "0..*" DocumentLock : holds
    User "1" --> "0..*" AuditEntry : performs
    Person "1" *-- "0..*" RoleGrant : granted
    RoleGrant "0..*" --> "1" Role : of
    Role "0..*" --> "0..*" Permission : grants
    AuditEntry "1" *-- "0..*" AuditChange : details
```

## Figure 4.3.8.1 Laboratory file synchronization

![Figure 4.3.8.1 Laboratory file synchronization](<final/Figure 4.3.8.1 Laboratory file synchronization.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class LaboratoryFolder {
        +name: Char
        +category: Selection
        +sync_mode: Selection
        +status: Selection
        +retention_until: Date
        +action_turn_on()
        +action_turn_off()
        +action_archive_folder()
    }
    class LaboratoryFolderMember {
        +role: Selection
    }
    class LaboratoryFile {
        +path: Char
        +current_number: Integer
        +locked_until: Datetime
        +action_open()
    }
    class LaboratoryUpload {
        +path: Char
        +claimed_sha256: Char
        +status: Selection
        +failure_code: Char
        +expires_at: Datetime
        +finalized_at: Datetime
    }
    class LaboratoryFileVersion {
        +number: Integer
        +source: Selection
        +sha256: Char
        +approval_state: Selection
        +action_sign()
        +action_reject()
        +action_withdraw()
        +action_download()
    }
    class LaboratoryFileLock {
        +status: Selection
        +expires_at: Datetime
        +released_at: Datetime
        +action_release()
    }
    class LaboratoryContent {
        +object_key: Char
        +state: Selection
        +sha256: Char
    }
    class LaboratoryDevice {
        +name: Char
        +platform: Selection
        +status: Selection
        +last_seen_at: Datetime
        +action_revoke()
    }
    LaboratoryFolder "1" *-- "0..*" LaboratoryFolderMember : shared with
    LaboratoryFolder "1" *-- "0..*" LaboratoryFile : holds
    LaboratoryFolder "1" *-- "0..*" LaboratoryUpload : receives
    LaboratoryFile "1" *-- "1..*" LaboratoryFileVersion : kept as
    LaboratoryFile "1" *-- "0..*" LaboratoryFileLock : locked by
    LaboratoryFileVersion "0..*" --> "1" LaboratoryContent : stored as
    LaboratoryUpload "0..*" --> "1" LaboratoryDevice : sent from
```

## Figure 4.3.9.1 Outsourced testing and subcontract dispatches

![Figure 4.3.9.1 Outsourced testing and subcontract dispatches](<final/Figure 4.3.9.1 Outsourced testing and subcontract dispatches.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class Subcontractor {
        +code: Char
        +active: Boolean
    }
    class SubcontractDispatch {
        +code: Char
        +status: Selection
        +sent_date: Date
        +expected_date: Date
        +received_date: Date
        +delivery_service: Char
        +tracking_number: Char
        +failure_reason: Text
        +action_send()
        +action_receive()
        +action_cancel()
    }
    class SubcontractCost {
        +price: Monetary
        +currency_id: Integer
    }
    class AccreditationCertificate {
        +code: Char
        +issuing_body: Char
        +valid_from: Date
        +valid_until: Date
        +action_import_scope()
    }
    class AccreditationScopeLine {
        +code: Char
    }
    class SampleTest {
        +status: Selection
        +outsourcing_suggested: Boolean
        +action_enter_result()
    }
    class TestResult {
        +value: Float
        +value_text: Char
        +status: Selection
        +action_sign()
    }
    Subcontractor "1" --> "0..*" SubcontractDispatch : receives
    Subcontractor "1" *-- "0..*" SubcontractCost : charges by
    Subcontractor "1" --> "0..*" AccreditationCertificate : accredited by
    AccreditationCertificate "1" *-- "1..*" AccreditationScopeLine : contains
    SubcontractDispatch "0..*" --> "1..*" SampleTest : carries
    SampleTest "1" *-- "0..*" TestResult : measured as
```

## Figure 4.3.10.1 Regulatory catalog onboarding and compliance

![Figure 4.3.10.1 Regulatory catalog onboarding and compliance](<final/Figure 4.3.10.1 Regulatory catalog onboarding and compliance.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class OnboardingSource {
        +adapter: Char
        +host: Char
        +start_url: Char
        +enabled: Boolean
    }
    class OnboardingOrganisation {
        +external_key: Char
        +name: Char
        +tax_id: Char
        +accreditation_code: Char
    }
    class OnboardingRun {
        +name: Char
        +state: Selection
        +page_count: Integer
        +skipped_count: Integer
        +staged_count: Integer
        +action_start()
        +action_cancel()
        +action_refresh_organisations()
    }
    class OnboardingSnapshot {
        +url: Char
        +content_type: Char
        +checksum: Char
        +fetched_at: Datetime
    }
    class OnboardingStagedRecord {
        +kind: Selection
        +action: Selection
        +match_suggested: Boolean
        +state: Selection
        +reject_reason: Text
        +action_confirm_match()
        +action_accept()
        +action_reject()
        +action_reopen()
    }
    class AccreditationCertificate {
        +code: Char
        +valid_from: Date
        +valid_until: Date
        +action_import_scope()
    }
    class QualityRegistration {
        +code: Char
        +valid_from: Date
        +valid_until: Date
        +report_mark: Char
    }
    class ParameterMethod {
        +default_unit: Char
        +active: Boolean
    }
    class ReportTemplateVersion {
        +language: Selection
        +number: Integer
        +state: Selection
        +action_make_available()
    }
    OnboardingSource "1" *-- "0..*" OnboardingOrganisation : lists
    OnboardingOrganisation "0..1" --> "0..*" OnboardingRun : collected by
    OnboardingRun "1" *-- "0..*" OnboardingSnapshot : fetches
    OnboardingSnapshot "1" --> "0..*" OnboardingStagedRecord : stages
    OnboardingRun "1" *-- "0..*" OnboardingStagedRecord : produces
    OnboardingStagedRecord "0..*" --> "0..1" AccreditationCertificate : promotes
    OnboardingStagedRecord "0..*" --> "0..1" ParameterMethod : promotes
    QualityRegistration "0..*" --> "0..*" ParameterMethod : covers
    QualityRegistration "0..*" --> "0..*" ReportTemplateVersion : prints mark on
```

## Figure 4.3.11.1 Customer support, feedback and multi-channel notifications

![Figure 4.3.11.1 Customer support, feedback and multi-channel notifications](<final/Figure 4.3.11.1 Customer support, feedback and multi-channel notifications.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class Customer {
        +code: Char
        +active: Boolean
    }
    class SaleOrder {
        +order_status: Selection
        +action_submit()
    }
    class SupportRequest {
        +code: Char
        +subject: Char
        +status: Selection
        +closed_at: Datetime
        +portal_open()
        +action_take()
        +action_close()
    }
    class Rating {
        +rating: Integer
        +feedback: Text
    }
    class NotificationContact {
        +partner_id: Integer
        +contact_id: Integer
    }
    class MailMessageSubtype {
        +code: Char
        +name: Char
        +mandatory: Boolean
    }
    class NotificationEventRecipient {
        +role_id: Integer
        +department_id: Integer
    }
    class NotificationPreference {
        +channel: Selection
        +enabled: Boolean
    }
    class MailNotification {
        +notification_type: Selection
        +notification_status: Selection
    }
    Customer "1" --> "0..*" SaleOrder : places
    Customer "1" --> "0..*" SupportRequest : opens
    SaleOrder "0..1" --> "0..*" SupportRequest : subject of
    SaleOrder "1" --> "0..1" Rating : rated by
    Customer "1" *-- "0..*" NotificationContact : routes to
    MailMessageSubtype "1" *-- "0..*" NotificationEventRecipient : targets
    MailMessageSubtype "1" --> "0..*" NotificationPreference : configured by
    MailMessageSubtype "1" --> "0..*" MailNotification : triggers
    NotificationContact "0..*" --> "0..*" MailNotification : receives
```

## Figure 4.3.12.1 Medilab Mobile devices, offline handover and push delivery

![Figure 4.3.12.1 Medilab Mobile devices, offline handover and push delivery](<final/Figure 4.3.12.1 Medilab Mobile devices, offline handover and push delivery.png>)

Its classes and relations, as the build reads them:

```mermaid
classDiagram
    class LaboratoryDevice {
        +name: Char
        +platform: Selection
        +last_seen_at: Datetime
        +revoked_at: Datetime
        +action_revoke()
    }
    class MobileDevice {
        +token: Char
        +platform: Selection
        +last_seen_at: Datetime
        +active: Boolean
        +turn_off()
    }
    class PushDelivery {
        +status: Selection
        +sent_at: Datetime
        +error: Text
    }
    class HandoverRecord {
        +code: Char
        +status: Selection
        +handed_over_at: Datetime
        +signed_at: Datetime
        +action_sign()
    }
    class Sample {
        +code: Char
        +status: Selection
        +condition: Selection
        +action_receive()
    }
    class Task {
        +action: Char
        +status: Selection
        +deadline: Datetime
        +action_claim()
        +action_done()
    }
    class TestResult {
        +value: Float
        +value_text: Char
        +status: Selection
        +action_sign()
    }
    LaboratoryDevice "1" --> "0..1" MobileDevice : binds push
    MobileDevice "1" --> "0..*" PushDelivery : receives
    MobileDevice "0..1" --> "0..*" HandoverRecord : signs
    HandoverRecord "0..*" --> "1..*" Sample : hands over
    Sample "1" --> "0..*" Task : tracked by
    Sample "1" --> "0..*" TestResult : measured as
```

## Related documents

- [State diagrams](../state-diagram/readme.md)
- [Sequence diagrams](../sequence-diagram/readme.md)
- [Reports](../readme.md)
