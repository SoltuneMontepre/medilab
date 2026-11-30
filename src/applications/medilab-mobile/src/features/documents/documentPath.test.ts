import { documentPath } from "./documentPath";

describe("documentPath", () => {
  it("opens test requests, test reports, change requests and calendar events on their mobile screens", () => {
    expect(documentPath({ model: "medilab.test.request", id: 4 })).toEqual({
      pathname: "/test-requests/[id]",
      params: { id: "4" },
    });
    expect(documentPath({ model: "medilab.test.report", id: 9 })).toEqual({
      pathname: "/test-reports/[id]",
      params: { id: "9" },
    });
    expect(documentPath({ model: "medilab.change.request", id: 15 })).toEqual({
      pathname: "/change-requests/[id]",
      params: { id: "15" },
    });
    expect(documentPath({ model: "calendar.event", id: 22 })).toBe("/calendar");
  });

  it("keeps orders, invoices and payments on the web document screen", () => {
    expect(documentPath({ model: "sale.order", id: 5 })).toEqual({
      pathname: "/documents/[model]/[id]",
      params: { model: "sale.order", id: "5" },
    });
    expect(documentPath({ model: "account.move", id: 6 })).toEqual({
      pathname: "/documents/[model]/[id]",
      params: { model: "account.move", id: "6" },
    });
    expect(documentPath({ model: "account.payment", id: 7 })).toEqual({
      pathname: "/documents/[model]/[id]",
      params: { model: "account.payment", id: "7" },
    });
  });
});
