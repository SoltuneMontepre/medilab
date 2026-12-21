import type { Href } from "expo-router";

import type { DocumentReference } from "../../api";

// The models the app opens on screens of their own: tasks, samples, sample tests, results, handover records,
// subcontract dispatches, support requests and conversations.
const TASK_MODEL = "medilab.task";
const SAMPLE_MODEL = "medilab.sample";
export const SAMPLE_TEST_MODEL = "medilab.sample.test";
const RESULT_MODEL = "medilab.test.result";
const TEST_REQUEST_MODEL = "medilab.test.request";
const TEST_REPORT_MODEL = "medilab.test.report";
const CHANGE_REQUEST_MODEL = "medilab.change.request";
const HANDOVER_RECORD_MODEL = "medilab.handover.record";
const SUBCONTRACT_DISPATCH_MODEL = "medilab.subcontract.dispatch";
const CALENDAR_EVENT_MODEL = "calendar.event";
const SUPPORT_REQUEST_MODEL = "medilab.support.request";
const CONVERSATION_MODEL = "discuss.channel";
// The documents whose chatter the app shows.
export const CHATTER_MODELS = ["medilab.task", "medilab.test.request"];

/** The app's address of a document, which its screen opens with the person's rights: a task opens on its task
 * screen, a sample on its sample screen, a sample test and a result on their bench screens, a test request on its
 * read-only screen, a test report and a change request on their signing screens, a report a delivery task opens on its
 * delivery screen, a handover record on its signature screen, a subcontract dispatch on its dispatch screen, a calendar
 * event on the personal calendar, a support request on its support screen, a conversation on its conversation screen,
 * and any other document on the document screen. */
export function documentPath(document: { model: string; id: number; screen?: string }): Href {
  if (document.screen === "report_delivery") {
    return reportDeliveryPath(document.id);
  }
  if (document.model === TASK_MODEL) {
    return taskPath(document.id);
  }
  if (document.model === SAMPLE_MODEL) {
    return samplePath(document.id);
  }
  if (document.model === SAMPLE_TEST_MODEL) {
    return sampleTestPath(document.id);
  }
  if (document.model === RESULT_MODEL) {
    return resultPath(document.id);
  }
  if (document.model === TEST_REQUEST_MODEL) {
    return testRequestPath(document.id);
  }
  if (document.model === TEST_REPORT_MODEL) {
    return testReportPath(document.id);
  }
  if (document.model === CHANGE_REQUEST_MODEL) {
    return changeRequestPath(document.id);
  }
  if (document.model === HANDOVER_RECORD_MODEL) {
    return handoverRecordPath(document.id);
  }
  if (document.model === SUBCONTRACT_DISPATCH_MODEL) {
    return subcontractDispatchPath(document.id);
  }
  if (document.model === CALENDAR_EVENT_MODEL) {
    return calendarPath();
  }
  if (document.model === SUPPORT_REQUEST_MODEL) {
    return supportRequestPath(document.id);
  }
  if (document.model === CONVERSATION_MODEL) {
    return conversationPath(document.id);
  }
  return { pathname: "/documents/[model]/[id]", params: { model: document.model, id: String(document.id) } };
}

export function taskPath(id: number): Href {
  return { pathname: "/tasks/[id]", params: { id: String(id) } };
}

/** The sample's screen; opened by a scanned label, it reads and receives the sample by that label. */
export function samplePath(id: number, label?: string): Href {
  return { pathname: "/samples/[id]", params: label ? { id: String(id), label } : { id: String(id) } };
}

export function sampleTestPath(id: number): Href {
  return { pathname: "/sample-tests/[id]", params: { id: String(id) } };
}

export function resultPath(id: number): Href {
  return { pathname: "/results/[id]", params: { id: String(id) } };
}

export function testRequestPath(id: number): Href {
  return { pathname: "/test-requests/[id]", params: { id: String(id) } };
}

export function testReportPath(id: number): Href {
  return { pathname: "/test-reports/[id]", params: { id: String(id) } };
}

export function reportDeliveryPath(reportId: number): Href {
  return { pathname: "/report-deliveries/[id]", params: { id: String(reportId) } };
}

export function subcontractDispatchPath(id: number): Href {
  return { pathname: "/subcontract-dispatches/[id]", params: { id: String(id) } };
}

export function changeRequestPath(id: number): Href {
  return { pathname: "/change-requests/[id]", params: { id: String(id) } };
}

export function calendarPath(): Href {
  return "/calendar";
}

export function handoverRecordPath(id: number): Href {
  return { pathname: "/handover-records/[id]", params: { id: String(id) } };
}

/** The screen where staff record a sample of the record at the customer's site. */
export function sampleAtSitePath(recordId: number, sample: { id: number; code: string }): Href {
  return {
    pathname: "/handover-records/[id]/samples/[sampleId]",
    params: { id: String(recordId), sampleId: String(sample.id), code: sample.code },
  };
}

export function supportRequestPath(id: number): Href {
  return { pathname: "/support/[id]", params: { id: String(id) } };
}

export function conversationPath(id: number): Href {
  return { pathname: "/conversations/[id]", params: { id: String(id) } };
}

export function chatterPath(document: DocumentReference): Href {
  return {
    pathname: "/chatter/[model]/[id]",
    params: { model: document.model, id: String(document.id), code: document.code },
  };
}
