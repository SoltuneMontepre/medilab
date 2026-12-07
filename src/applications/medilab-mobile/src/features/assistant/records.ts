import type { Href } from "expo-router";

import type { AssistantAction } from "../../api";
import type { IconName } from "../shared/Icon";
import { documentPath } from "../documents/documentPath";

// The documents the app shows on screens of its own, which a chip opens; any other record is named by its code.
const OWN_SCREENS = new Set([
  "medilab.task",
  "medilab.sample",
  "medilab.sample.test",
  "medilab.test.result",
  "medilab.test.request",
  "medilab.test.report",
  "medilab.change.request",
  "medilab.handover.record",
  "medilab.support.request",
]);

// The documents the app has a signing screen for: a result, a test report, a change request and a handover record.
const SIGNING_SCREENS = new Set([
  "medilab.test.result",
  "medilab.test.report",
  "medilab.change.request",
  "medilab.handover.record",
]);

// The icon of each document type's chip, as the web's chip shows it; a type not named shows a document.
const ICONS: Record<string, IconName> = {
  "medilab.task": "checkbox-marked-circle-outline",
  "medilab.person": "account-outline",
  "medilab.department": "account-group-outline",
  "medilab.sample": "water-outline",
  "medilab.sample.test": "flask-outline",
  "medilab.test.request": "clipboard-text-outline",
  "medilab.test.result": "test-tube",
  "medilab.test.report": "file-document-outline",
  "medilab.change.request": "file-edit-outline",
  "medilab.machine": "cog-outline",
  "medilab.machine.booking": "calendar-today",
  "sale.order": "receipt",
};

export function recordIcon(model: string): IconName {
  return ICONS[model] ?? "file-outline";
}

/** The app's screen of a record, or null when the app has none. */
export function recordPath(record: { model: string; id: number }): Href | null {
  return OWN_SCREENS.has(record.model) ? documentPath(record) : null;
}

/** The document a signing step is for: the document of its change, or the first record it names. */
export function signedDocument(action: AssistantAction): { model: string; id: number } | null {
  return action.summary?.document ?? action.records[0] ?? null;
}

/** The app's signing screen of the document, or null when it is signed on the web. */
export function signingPath(document: { model: string; id: number } | null): Href | null {
  return document && SIGNING_SCREENS.has(document.model) ? documentPath(document) : null;
}
