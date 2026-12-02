import type { Href } from "expo-router";

import type { Waiting } from "../../api";
import type { Translate } from "../../i18n";
import { COMMERCE_MODULE, type Person } from "../../person";
import type { IconName } from "../shared/Icon";

export interface App {
  label: string;
  icon: IconName;
  path: Href;
  testID: string;
  /** The count of the documents waiting in the app, when it counts them. */
  waiting?: keyof Waiting;
}

/** The apps the person may use besides the tabs, as the web's app drawer lists them: the personal calendar, the
 * results and test reports waiting for their signature, the change requests waiting for their approval, the handover
 * records and, with E-commerce installed, the support requests. */
export function apps(person: Person, t: Translate): App[] {
  const { can } = person.me;
  const listed: App[] = [
    { label: t("apps.calendar"), icon: "calendar-month-outline", path: "/calendar", testID: "app-calendar" },
  ];
  if (can.sign_results) {
    listed.push({
      label: t("apps.results"),
      icon: "file-sign",
      path: "/results",
      testID: "app-results",
      waiting: "results",
    });
  }
  if (can.sign_reports) {
    listed.push({
      label: t("apps.testReports"),
      icon: "file-certificate-outline",
      path: "/test-reports",
      testID: "app-test-reports",
      waiting: "test_reports",
    });
  }
  if (can.sign_change_requests) {
    listed.push({
      label: t("apps.changeRequests"),
      icon: "file-edit-outline",
      path: "/change-requests",
      testID: "app-change-requests",
      waiting: "change_requests",
    });
  }
  if (can.read_handover_records) {
    listed.push({
      label: t("apps.handoverRecords"),
      icon: "clipboard-text-outline",
      path: "/handover-records",
      testID: "app-handover-records",
      waiting: "handover_records",
    });
  }
  if (person.modules.includes(COMMERCE_MODULE) && can.take_support_requests) {
    listed.push({
      label: t("apps.support"),
      icon: "lifebuoy",
      path: "/support",
      testID: "app-support",
      waiting: "support_requests",
    });
  }
  return listed;
}
