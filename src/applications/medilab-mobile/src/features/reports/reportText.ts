import type { CalendarEventKind, ChangeRequestStatus, ReportDeliveryStage, TestReportStatus, TestRequestStatus } from "../../api";
import type { BadgeTone } from "../shared/Badge";

const REPORT_TONES: Record<TestReportStatus, BadgeTone> = {
  draft: "info",
  signing: "warning",
  pending_signing: "warning",
  issued: "success",
  delivered: "success",
  replaced: "muted",
};

// A delivery waiting for someone at the laboratory is a warning; one under way is information.
const DELIVERY_TONES: Record<ReportDeliveryStage, BadgeTone> = {
  waiting: "warning",
  held: "warning",
  held_accreditation: "warning",
  pickup: "info",
  posting: "info",
  sent: "success",
};

const CHANGE_TONES: Record<ChangeRequestStatus, BadgeTone> = {
  requested: "warning",
  approved: "info",
  applied: "success",
  rejected: "danger",
};

const REQUEST_TONES: Record<TestRequestStatus, BadgeTone> = {
  draft: "muted",
  confirmed: "info",
  sample_received: "info",
  testing: "info",
  awaiting_approval: "warning",
  completed: "success",
  reported: "success",
  delivered: "success",
  cancelled: "danger",
};

const CALENDAR_KIND_TONES: Record<CalendarEventKind, BadgeTone> = {
  task: "info",
  machine_booking: "warning",
  location_booking: "success",
  event: "muted",
};

/** A status a newer server added, which this build does not know, shows as muted. */
export function reportTone(status: TestReportStatus): BadgeTone {
  return REPORT_TONES[status] ?? "muted";
}

export function deliveryTone(stage: ReportDeliveryStage | null): BadgeTone {
  return (stage && DELIVERY_TONES[stage]) ?? "muted";
}

export function changeRequestTone(status: ChangeRequestStatus): BadgeTone {
  return CHANGE_TONES[status];
}

export function testRequestTone(status: TestRequestStatus): BadgeTone {
  return REQUEST_TONES[status] ?? "muted";
}

export function calendarKindTone(kind: CalendarEventKind): BadgeTone {
  return CALENDAR_KIND_TONES[kind];
}
