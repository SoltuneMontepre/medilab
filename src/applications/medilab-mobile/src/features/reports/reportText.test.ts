import type { TestReportStatus, TestRequestStatus } from "../../api";
import { reportTone, testRequestTone } from "./reportText";

describe("report and request tones", () => {
  it("shows a report and a request sent to the customer as done", () => {
    expect(reportTone("delivered")).toBe("success");
    expect(testRequestTone("delivered")).toBe("success");
  });

  it("shows a status this build does not know as muted", () => {
    expect(reportTone("archived" as string as TestReportStatus)).toBe("muted");
    expect(testRequestTone("archived" as string as TestRequestStatus)).toBe("muted");
  });
});
