import type { Locale } from "./i18n";

// The path of MediLab's API under the server address.
const API_PATH = "/medilab/api/v1";
// Seconds a call waits for MediLab before it counts as unreachable, unless the call names its own.
const TIMEOUT_SECONDS = 20;

/** MediLab refused the call: the app acts on the code and shows the message, which is in the person's language. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/** MediLab could not be reached, so the call changed nothing. */
export class UnreachableError extends Error {}

export interface Call {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  key?: string | null;
  headers?: Record<string, string>;
  /** Seconds to wait for MediLab, for a call that takes longer than most, such as the assistant's turn. */
  timeoutSeconds?: number;
}

/** The address of MediLab's API at the path. */
export function apiUrl(serverUrl: string, path: string): string {
  return serverUrl + API_PATH + path;
}

/** Calls MediLab's API at the path and answers its JSON, or null for an answer without content. */
export async function callApi<T>(serverUrl: string, language: Locale, path: string, call: Call = {}): Promise<T | null> {
  const headers: Record<string, string> = {
    ...call.headers,
    Accept: "application/json",
    "Accept-Language": language,
  };
  if (call.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (call.key) {
    headers.Authorization = `Bearer ${call.key}`;
  }
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), (call.timeoutSeconds ?? TIMEOUT_SECONDS) * 1000);
  let response: Response;
  try {
    response = await fetch(apiUrl(serverUrl, path), {
      method: call.method ?? "GET",
      headers,
      body: call.body === undefined ? undefined : JSON.stringify(call.body),
      signal: controller.signal,
    });
  } catch {
    throw new UnreachableError();
  } finally {
    clearTimeout(timeout);
  }
  if (response.status === 204) {
    return null;
  }
  const answer = await response.json().catch(() => null);
  if (response.ok && answer !== null) {
    return answer as T;
  }
  if (answer?.error?.code) {
    throw new ApiError(answer.error.code, answer.error.message, response.status);
  }
  // Something other than MediLab answered, such as a proxy while MediLab is down.
  throw new UnreachableError();
}

export interface Device {
  id: number;
  name: string;
  platform: string;
  status: string;
}

export interface SignedIn {
  key: string;
  device: Device;
}

/** The document a notification or a push is about. */
export interface DocumentReference {
  model: string;
  id: number;
  code: string;
}

export interface Notification {
  id: number;
  event: string | null;
  title: string;
  date: string;
  read: boolean;
  document: DocumentReference | null;
}

export interface NotificationPage {
  notifications: Notification[];
  next_after: number | null;
}

/** An event and whether it is pushed to the person's phones. */
export interface PushPreference {
  event: string;
  name: string;
  mandatory: boolean;
  push: boolean;
}

/** A document as the person may read it, with the app's screen for it and its address on the web. */
export interface MediLabDocument extends DocumentReference {
  title: string;
  screen: string;
  url: string;
}

/** The signature the person keeps, and until when this phone signs without another code. */
export interface MySignature {
  has_signature: boolean;
  has_authenticator: boolean;
  confirmed_until: string | null;
  /** The PNG in base64. */
  image: string | null;
}

/** The person signed in and what they may do, as the web's buttons show it. */
export interface Me {
  name: string;
  login: string;
  department: string;
  roles: string[];
  can: {
    create_tasks: boolean;
    assign_tasks: boolean;
    read_handover_records: boolean;
    scan_samples: boolean;
    hand_over_samples?: boolean;
    sign_results: boolean;
    sign_reports: boolean;
    sign_change_requests: boolean;
    take_support_requests?: boolean;
  };
}

/** How many documents wait for the person in each app; an app they may not use counts none. */
export interface Waiting {
  results: number;
  test_reports: number;
  change_requests: number;
  handover_records: number;
  /** Given only with E-commerce installed. */
  support_requests?: number;
}

/** The installed MediLab modules, so the app shows only the screens of the modules installed. */
export interface ModuleList {
  modules: string[];
}

export type TaskStatus = "open" | "assigned" | "in_progress" | "done" | "cancelled";

/** The document a task opens, with the app's screen for it. */
export interface TaskDocument extends DocumentReference {
  screen: string;
}

export interface Task {
  id: number;
  name: string;
  type: string;
  status: TaskStatus;
  action: string;
  deadline: string | null;
  planned_start: string | null;
  planned_end: string | null;
  done_at: string | null;
  department: string;
  assignee: string;
  location: string;
  closed_by_system: boolean;
  document: TaskDocument | null;
}

export interface TaskStep {
  minutes: number;
  instruction: string;
  note: string;
  location: string;
}

/** A sample a collection task is for, with its status, whether staff recorded it at the customer's site and how many of
 * its expected samples are still missing after a signed handover record. */
export interface CollectionSample {
  id: number;
  code: string;
  sampling_location: string;
  status: string;
  status_label: string;
  recorded: boolean;
  missing_count: number;
}

/** What the person may do on a task: a collection task offers no `done`, and `fail` while its trip has no signed
 * handover record. */
export interface TaskActions {
  claim: boolean;
  start: boolean;
  done: boolean;
  assign: boolean;
  arrive: boolean;
  fail: boolean;
}

/** A task of the day, with the actions its screen offers. */
export interface DayTask extends Task {
  actions: TaskActions;
}

/** A task with its note, its method's steps, the samples a collection task is for, the handover record of a started
 * collection, draft or signed, and the actions the person may take on it. */
export interface TaskDetail extends Task {
  note: string;
  reassign_reason: string;
  cancel_reason: string;
  assigned_by: string;
  steps: TaskStep[];
  samples: CollectionSample[];
  handover_record_id: number | null;
  handover_record_signed: boolean;
  actions: TaskActions;
}

/** The person's day, as the Tasks app opens on it. */
export interface TaskDay {
  person: string;
  open_count: number;
  overdue_count: number;
  due_today_count: number;
  finished_count: number;
  finished_week_count: number;
  claimable_count: number;
  next_up: DayTask[];
  planned_today: DayTask[];
  claimable: DayTask[];
}

export type TaskList = "open" | "finished" | "queue";

export interface TaskPage {
  tasks: Task[];
  next_after: number | null;
}

/** The people and the departments a task may go to. */
export interface Assignees {
  people: { id: number; name: string; department: string }[];
  departments: { id: number; name: string }[];
}

/** A sample's handover to the person's department and its receipt. */
export interface SampleHandover {
  department: string;
  received_at: string | null;
  received_by: string;
  can_receive: boolean;
}

/** A sample as the person may see it, with its handover to their department, the unassigned testing tasks of their
 * department on it, whether they may photograph it and whether they may ask for it to be collected again. The customer
 * is null for a person who may not see it, such as a tester, who never adds or sees photos either. The portion is the
 * one whose label was scanned, null for the sample's own label. */
export interface Sample {
  id: number;
  code: string;
  status: string;
  sample_type: string;
  physical_state: string;
  form: string;
  container: string;
  received_at: string | null;
  storage_location: string;
  sampling_location: string;
  note: string;
  customer: string | null;
  customer_sample_name: string | null;
  handover: SampleHandover | null;
  tasks: Task[];
  can_add_photos: boolean;
  tests_samples: boolean;
  label_printed: boolean;
  handover_departments: HandoverDepartment[];
  can_collect_again: boolean;
  portion: SamplePortion | null;
}

/** A portion of a sample split for one department, with its own label: its code, its department, the tests it goes
 * to and whether that department is the person's. */
export interface SamplePortion {
  code: string;
  department: { id: number; name: string };
  tests: string[];
  own: boolean;
}

/** A department that tests a sample and does not have it yet, which the person may hand it over to. */
export interface HandoverDepartment {
  id: number;
  name: string;
}

/** A photo of a sample MediLab has. */
export interface SamplePhoto {
  id: number;
  name: string;
  mimetype: string;
  created_at: string;
  created_by: string;
}

export type ResultStatus = "none" | "requested" | "approved" | "rejected";

export type Conclusion = "pass" | "fail" | "insufficient";

/** Whether a way of testing gives numbers or descriptions. */
export type ResultNature = "quantitative" | "descriptive";

/** How a number of a quantitative way is reported; MediLab writes the printed text from it. */
export type QuantitativeKind = "measured" | "below_loq" | "not_detected";

export type ResultKind = QuantitativeKind | "descriptive";

/** A result as the list of results waiting for the person's signature shows it. */
export interface ResultSummary {
  id: number;
  code: string;
  parameter: string;
  value_display: string;
  unit: string;
  status: ResultStatus;
  entered_by: string;
  entered_at: string | null;
  warned: boolean;
}

/** A result with its limit, its warnings and what the person may do with it, as the web's form shows them. */
export interface Result extends ResultSummary {
  sample_test_id: number;
  way: string;
  value: number | null;
  kind: ResultKind | null;
  nature: ResultNature;
  lod: number | null;
  loq: number | null;
  value_text: string;
  decimals: number;
  comparison_requested: boolean;
  conclusion: Conclusion | null;
  conclusion_label: string;
  limit: string;
  limit_missing: boolean;
  status_label: string;
  warnings: string[];
  rejection_reason: string;
  actions: { edit: boolean; sign: boolean; reject: boolean };
}

export interface ResultPage {
  results: ResultSummary[];
  next_after: number | null;
}

/** A sample test at the bench, with the unit and decimals of its way of testing and its reported result. */
export interface SampleTest {
  id: number;
  code: string;
  parameter: string;
  way: string;
  due_date: string | null;
  status: string;
  unit: string;
  decimals: number;
  nature: ResultNature;
  lod: number | null;
  loq: number | null;
  regulation: string;
  comparison_requested: boolean;
  can_enter_result: boolean;
  result: Result | null;
  standards?: TestStandards;
}

/** The standards a sample test is done and compared under: its method, its accreditation, its sample's regulation with
 * the limit for its parameter, its LOD and LOQ, and the warnings they give. */
export interface TestStandards {
  method_code: string;
  method_name: string;
  has_steps: boolean;
  accreditation: "" | "accredited" | "subcontracted" | "unlocked" | "locked" | "lapsed" | "not_accredited";
  accreditation_label: string;
  certificates: { id: number; code: string; valid_until: string }[];
  unlocked_by: string;
  unlock_reason: string;
  regulation_code: string;
  comparison: boolean;
  limit: string;
  lod: string;
  loq: string;
  warnings: string[];
}

/** A person of the laboratory, for conversations and mentions. */
export interface PersonName {
  id: number;
  name: string;
}

export interface MessageAttachment {
  id: number;
  name: string;
  mimetype: string;
}

/** A message of a conversation or of a document's chatter, as people wrote it. */
export interface Message {
  id: number;
  author: string;
  mine: boolean;
  date: string;
  text: string;
  note: boolean;
  attachments: MessageAttachment[];
}

export interface MessagePage {
  messages: Message[];
}

/** A direct or group conversation of the person, as Discuss on the web has it. */
export interface Conversation {
  id: number;
  type: "chat" | "group";
  name: string;
  unread: number;
  muted: boolean;
  members: PersonName[];
  last_message: Message | null;
}

/** A file the app sends with a message, in base64. */
export interface NewFile {
  name: string;
  mimetype: string;
  data: string;
}

export type SupportRequestStatus = "open" | "answered" | "closed";

export type SupportRequestList = "mine" | "waiting";

/** A customer's support request, as sales handle it on the web. */
export interface SupportRequest {
  id: number;
  code: string;
  subject: string;
  status: SupportRequestStatus;
  customer: string;
  order: string;
  handled_by: string;
  opened_at: string;
}

export interface SupportMessage {
  id: number;
  author: string;
  body: string;
  date: string;
  from_customer: boolean;
}

/** A support request with the messages the customer and sales wrote, and what the person may do with it. */
export interface SupportRequestDetail extends SupportRequest {
  messages: SupportMessage[];
  actions: { take: boolean; answer: boolean };
}

export type HandoverRecordStatus = "draft" | "signed";

/** A handover record as the list of records shows it. */
export interface HandoverRecordSummary {
  id: number;
  code: string;
  request: string;
  handed_over_at: string;
  handed_over_by: string;
  status: HandoverRecordStatus;
  signed_at: string | null;
}

/** A sample on a handover record, with what was handed over against what was expected. */
export interface HandoverRecordSample {
  sample_id: number;
  code: string;
  sample_type: string;
  customer_sample_name: string | null;
  expected_count: number;
  actual_count: number;
  expected_sampling: ExpectedSamplingGroup[];
  physical_state: string;
  physical_state_code: PhysicalState | null;
  packaging_type: string;
  packaging_type_id: number | null;
  condition: string;
  condition_code: SampleCondition | null;
  condition_note: string;
}

/** A sampling group of a sample: the container and the amount in its unit its methods need together. */
export interface ExpectedSamplingGroup {
  container_type: string;
  amount: number;
  unit: string;
}

/** What the physical samples of a sample are handed over in, such as a bottle. */
export interface PackagingType {
  id: number;
  name: string;
}

export type PhysicalState = "solid" | "liquid" | "gas" | "semi_solid";

export type SampleCondition = "good" | "unusable" | "insufficient";

/** What staff record of a sample at the customer's site. */
export interface SampleAtSite {
  physical_state: PhysicalState | null;
  actual_count: number;
  packaging_type_id: number;
  condition: SampleCondition;
  condition_note: string | null;
}

/** Another handover record, by its code. */
export interface HandoverRecordReference {
  id: number;
  code: string;
}

/** A handover record with its samples, the phone it was signed on, the signed record it corrects, whether staff may
 * record samples on it at the site, whether the customer may sign it now and whether staff may correct it. */
export interface HandoverRecord extends HandoverRecordSummary {
  received_by: string;
  signed_device: string;
  samples: HandoverRecordSample[];
  can_record: boolean;
  can_sign: boolean;
  corrected_record: HandoverRecordReference | null;
  can_correct: boolean;
}

/** A draft handover record as the PDF that will be issued, in base64, with the token signing it sends back. */
export interface HandoverPreview {
  token: string;
  pdf: string;
}

export interface HandoverRecordPage {
  records: HandoverRecordSummary[];
  next_after: number | null;
}

export type TestReportStatus = "draft" | "signing" | "pending_signing" | "issued" | "delivered" | "replaced";

export type TestReportLanguage = "vi" | "en" | "bilingual";

/** A test report as the list of reports waiting for the person's signature shows it. */
export interface TestReportSummary {
  id: number;
  code: string;
  title: string;
  request: string;
  request_id: number | null;
  customer: string | null;
  version: number;
  language: TestReportLanguage;
  language_label: string;
  status: TestReportStatus;
  status_label: string;
  issued_at: string | null;
}

/** A printed result on a test report. */
export interface TestReportResult {
  id: number;
  sample_test_id: number;
  code: string;
  parameter: string;
  value_display: string;
  conclusion: Conclusion | null;
  conclusion_label: string;
  status: ResultStatus;
  status_label: string;
  entered_by: string;
}

/** A test report with its printed results and what the person may do with it. */
export interface TestReport extends TestReportSummary {
  digital_signing_pending: boolean;
  can_view_pdf: boolean;
  candidate_id: number | null;
  rejection_reason: string;
  results: TestReportResult[];
  actions: { sign: boolean; reject: boolean };
  delivery: ReportDelivery | null;
}

/** The VNPT SmartCA transaction the holder confirms in the VNPT SmartCA app before it expires. */
export interface SmartcaTransaction {
  tran_code: string;
  client_id: string;
  expires_at: string;
}

/** A test report just signed: with the SmartCA transaction to confirm, while the holder must confirm it. */
export interface SignedTestReport extends TestReport {
  smartca?: SmartcaTransaction;
}

export type DigitalSigningState = "waiting" | "signed" | "refused" | "expired";

/** A test report after MediLab checked its VNPT SmartCA transaction, with what the check found. */
export interface CheckedTestReport extends TestReport {
  digital_signing: { state: DigitalSigningState; message: string };
}

export interface TestReportPage {
  reports: TestReportSummary[];
  next_after: number | null;
}

/** Where the delivery of an issued report stands; `held` only with E-commerce. */
export type ReportDeliveryStage = "waiting" | "held" | "held_accreditation" | "pickup" | "posting" | "sent";

export type ReportDeliveryMethod = "in_person" | "post" | "email" | "other";

/** The methods Start Delivery offers. */
export type ReportDeliveryStartMethod = "email" | "in_person" | "post";

/** A contact a report goes to: the customer or one of its contacts. */
export interface ReportRecipient {
  id: number;
  name: string;
  email: string;
  emailable: boolean;
  phone: string;
  address: string;
}

/** The delivery of a test report to the customer, with the delivery buttons the web's report form shows the person. */
export interface ReportDelivery {
  report_id: number;
  code: string;
  request: string;
  customer: string;
  stage: ReportDeliveryStage | null;
  stage_label: string;
  method: ReportDeliveryMethod;
  method_label: string;
  note: string;
  recipient: ReportRecipient | null;
  pickup_at: string | null;
  started_at: string | null;
  started_by: string;
  posting_by: string;
  delivered_at: string | null;
  delivered_by: string;
  received_by: string;
  waiting_days: number;
  late: boolean;
  start_refusal: string;
  actions: { start_delivery: boolean; record_delivery: boolean; revoke_delivery: boolean };
}

/** What the Start Delivery form opens with. */
export interface ReportDeliveryStartForm {
  method: ReportDeliveryStartMethod;
  recipient_id: number | null;
  postal_address: string;
  recipients: ReportRecipient[];
}

/** Starting a report's delivery: the address only by post, the appointment only in person. */
export interface ReportDeliveryStart {
  method: ReportDeliveryStartMethod;
  recipient_id: number;
  postal_address?: string;
  pickup_at?: string | null;
}

/** Recording a report's delivery: who received it and when, now when left out. */
export interface ReportDeliveryRecord {
  received_by?: string;
  delivered_at?: string;
}

export type SubcontractDispatchStatus = "draft" | "sent" | "received" | "cancelled";

/** A sample test of a dispatch, as the printed dispatch lists it. */
export interface DispatchSampleTest {
  id: number;
  parameter: string;
  method: string;
  due_date: string | null;
  status: string;
  status_label: string;
}

/** A sample of a dispatch with its tests the person may read. */
export interface DispatchSample {
  id: number;
  code: string;
  sample_type: string;
  tests: DispatchSampleTest[];
}

/** A dispatch of outsourced tests to a subcontractor, with the carrier's buttons the web's form shows the person. */
export interface SubcontractDispatch {
  id: number;
  code: string;
  status: SubcontractDispatchStatus;
  status_label: string;
  subcontractor: { name: string; address: string; contact: string; phone: string };
  courier: string;
  carried_by_me: boolean;
  delivery_service: string;
  tracking_number: string;
  sent_date: string | null;
  expected_date: string | null;
  received_date: string | null;
  failure_reason: string;
  note: string;
  hand_over_refusal: string;
  samples: DispatchSample[];
  actions: { hand_over: boolean; report_failure: boolean };
}

/** Handing a dispatch over: a delivery service needs its tracking number. */
export interface DispatchHandOver {
  delivery_service?: string;
  tracking_number?: string;
}

export type ChangeRequestStatus = "requested" | "approved" | "rejected" | "applied";

/** A change request as the list waiting for the person's approval shows it. */
export interface ChangeRequestSummary {
  id: number;
  code: string;
  document_name: string;
  requested_change: string;
  requested_by: string;
  requested_at: string | null;
  status: ChangeRequestStatus;
  status_label: string;
}

/** A change request with its reason, target documents and available actions. */
export interface ChangeRequest extends ChangeRequestSummary {
  reason: string;
  rejection_reason: string;
  document: TaskDocument | null;
  new_document: TaskDocument | null;
  actions: { sign: boolean; reject: boolean };
}

export interface ChangeRequestPage {
  change_requests: ChangeRequestSummary[];
  next_after: number | null;
}

export type TestRequestStatus =
  | "draft"
  | "confirmed"
  | "sample_received"
  | "testing"
  | "awaiting_approval"
  | "completed"
  | "reported"
  | "delivered"
  | "cancelled";

export interface TestRequestSampleTest {
  id: number;
  code: string;
  parameter: string;
  status: string;
}

export interface TestRequestSample {
  id: number;
  code: string;
  sample_type: string;
  customer_sample_name: string | null;
  status: string;
  tests: TestRequestSampleTest[];
}

export interface TestRequestReport {
  id: number;
  code: string;
  title: string;
  version: number;
  status: TestReportStatus;
  status_label: string;
}

/** A test request read-only, with its samples, tests and reports. */
export interface TestRequest {
  id: number;
  code: string;
  status: TestRequestStatus;
  status_label: string;
  request_date: string | null;
  committed_date: string | null;
  priority: boolean;
  note: string;
  customer: string | null;
  samples: TestRequestSample[];
  reports: TestRequestReport[];
}

export type CalendarEventKind = "task" | "machine_booking" | "location_booking" | "event";

/** An active calendar event the person attends. */
export interface CalendarEvent {
  id: number;
  name: string;
  start: string;
  stop: string;
  allday: boolean;
  location: string;
  kind: CalendarEventKind;
  document: TaskDocument | null;
}

export interface CalendarEventList {
  events: CalendarEvent[];
}

export type AssistantMode = "read_only" | "ask_first" | "act";

/** A message a new conversation offers to send, as the administrator lists it. */
export interface AssistantStarter {
  id: number;
  text: string;
}

/** A conversation with the assistant, as its history lists it. */
export interface AssistantConversation {
  id: number;
  title: string;
  mode: AssistantMode;
  /** In UTC, as `YYYY-MM-DD HH:MM:SS`. */
  last_used_at: string;
}

/** A record the assistant names, as a chip. */
export interface AssistantRecord {
  model: string;
  id: number;
  type: string;
  icon: string;
  code: string;
  name: string;
  status: string;
}

export type AssistantActionState =
  "proposed" | "waiting" | "done" | "refused" | "failed" | "cancelled" | "signing" | "skipped";

/** One changed value of a change the assistant proposes. */
export interface AssistantFieldChange {
  field: string;
  before: string;
  after: string;
}

/** A line of a document a change adds, changes or removes, such as an order's, with its own changed values. */
export interface AssistantSummaryLine {
  state: "added" | "changed" | "removed";
  label: string;
  changes: AssistantFieldChange[];
}

/** A slot of a booking, in the person's time zone. */
export interface AssistantSlot {
  start: string;
  end: string | null;
}

/** A booking a change to a schedule moves, with its machine, its slot before and after and whether the move is safe. */
export interface AssistantMove {
  record: { model: string; id: number; name: string };
  machine: string;
  from: AssistantSlot | null;
  to: AssistantSlot | null;
  state: "safe" | "at_risk" | "conflict";
}

/** A file a change attaches to a record. */
export interface AssistantSummaryFile {
  id: number;
  name: string;
  mimetype: string;
  size: number;
}

/** What the person should know before deciding on a change; one to `acknowledge` is ticked before Do it. */
export interface AssistantWarning {
  text: string;
  acknowledge: boolean;
}

/** What a change would do, as its card shows it: the values it sets, the lines it adds, changes or removes, the
 * bookings it moves, or the files it attaches, with the warnings to read first. */
export interface AssistantSummary {
  kind?: string;
  document?: { model: string; id: number; name: string } | null;
  changes?: AssistantFieldChange[];
  lines?: AssistantSummaryLine[];
  moves?: AssistantMove[];
  /** How many bookings move, when the card lists only the first ones. */
  moves_count?: number;
  counts?: Record<string, number>;
  label?: string;
  files?: AssistantSummaryFile[];
  warnings?: AssistantWarning[];
}

/** The state of a line of a plan's card: waiting for Do it, being made, made, not made, or not attempted. */
export type AssistantLineState = "proposed" | "running" | "done" | "failed" | "skipped";

/** One change of a plan's card, which one Do it makes in order with the others. */
export interface AssistantPlanLine {
  id: number;
  operation: string;
  label: string;
  running_label: string;
  done_label: string;
  summary: AssistantSummary | null;
  state: AssistantLineState;
  confirmation: string;
  records: AssistantRecord[];
  /** Why it was not made, for a failed line, or not attempted or left out, for a skipped one. */
  message: string;
  /** The places of the earlier lines of its plan it depends on. */
  after?: number[];
}

/** A change the assistant proposed or made, or a plan's card of several changes with its lines in `actions`. */
export interface AssistantAction {
  id: number;
  operation: string;
  label: string;
  running_label?: string;
  done_label?: string;
  summary: AssistantSummary | null;
  state: AssistantActionState;
  result: { refused?: string; message?: string } | null;
  /** The sentence that says it was done, worded from its result; empty until it is done. */
  confirmation: string;
  records: AssistantRecord[];
  actions?: AssistantPlanLine[];
}

/** Where on MediLab's screens the person does what the assistant cannot do for them, as `guide.where` answers it. */
export interface AssistantGuide {
  subject: string;
  record: AssistantRecord | null;
  instead: string;
  steps: { label: string }[];
  reachable: boolean;
  reason: string;
}

/** The daily limit a person or the laboratory is past, with the person's request for more of the day. */
export interface AssistantLimit {
  scope: "person" | "laboratory";
  used: number;
  limit: number;
  resets_at: string;
  request: { id: number; state: "requested" | "granted" | "declined" } | null;
  can_request: boolean;
  message: string;
}

export type AssistantQuestionKind = "yes_no" | "records" | "values" | "value";

/** A document the person signs on its own screen, from a change the assistant keeps `signing` until they leave it: what
 * refuses the signature anyway, what they must set up first, and how the signing stands. */
export interface AssistantSign {
  action_id: number;
  model: string;
  id: number;
  title: string;
  blocked: string | null;
  needs: string[];
  state: AssistantActionState;
}

/** One event of a turn, as the web is given it. */
export type AssistantEvent =
  | {
      type: "person";
      id: number | string;
      text: string;
      images: { id: number; name: string }[];
      records: AssistantRecord[];
      at: string;
      action: number | false;
    }
  | { type: "reply"; id: number | string; at: string }
  | { type: "title"; title: string }
  | { type: "writing" }
  | { type: "text"; text: string }
  | {
      type: "step";
      id: string;
      label: string;
      done_label: string;
      state: "running" | "done" | "refused" | "failed" | "skipped";
      /** For a line of a plan's card: the card's action and the line's place on it. */
      kind?: string;
      action?: number;
      index?: number;
    }
  | { type: "plan"; steps: { title: string; state: "pending" | "in_progress" | "completed" }[] }
  /** `decided` marks a card shown again where it is, such as the card a Do it made or a change withdrawn. */
  | { type: "action"; action: AssistantAction; decided?: boolean }
  | { type: "records"; records: AssistantRecord[] }
  | {
      type: "question";
      id: string;
      kind: AssistantQuestionKind;
      text: string;
      records: AssistantRecord[];
      options: string[];
      value: string;
      placeholder: string;
      /** A question of several records, with those ticked at first. */
      multiple?: boolean;
      chosen?: { model: string; id: number }[];
    }
  | { type: "answered"; question: string; records: AssistantRecord[] }
  | { type: "guide"; id: string; guide: AssistantGuide }
  | ({ type: "sign" } & AssistantSign)
  | ({ type: "limit" } & AssistantLimit)
  | { type: "error"; message: string }
  | { type: "done"; usage: { person: number | null; laboratory: number | null } };

export interface AssistantConversationDetail extends AssistantConversation {
  events: AssistantEvent[];
}
