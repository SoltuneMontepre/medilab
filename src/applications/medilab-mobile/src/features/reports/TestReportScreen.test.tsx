import { fireEvent, screen, waitFor } from "@testing-library/react-native";
import { startActivityAsync } from "expo-intent-launcher";
import { router, useLocalSearchParams } from "expo-router";
import { Platform } from "react-native";

import type { TestReport } from "../../api";
import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { memoryDownloads, memoryFiles } from "../../testing/memoryFiles";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { CONFIRMED } from "../../testing/signature";
import { TestReportScreen } from "./TestReportScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn(), replace: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

const API = "https://lab.example/medilab/api/v1";

function draftReport(overrides: Partial<TestReport> = {}): TestReport {
  return {
    id: 12,
    code: "PKQ.2026.0004",
    title: "PKQ.2026.0004",
    request: "YC.26.11.0004",
    request_id: 8,
    customer: "Công ty Nước Uống Sạch",
    version: 1,
    language: "bilingual",
    language_label: "Song ngữ",
    status: "draft",
    status_label: "Nháp",
    issued_at: null,
    digital_signing_pending: false,
    can_view_pdf: true,
    candidate_id: 7,
    rejection_reason: "",
    results: [
      {
        id: 41,
        sample_test_id: 91,
        code: "PTN.26.11.0001",
        parameter: "Chì (Pb)",
        value_display: "0,004 mg/L",
        conclusion: "pass",
        conclusion_label: "Đạt",
        status: "approved",
        status_label: "Đã duyệt",
        entered_by: "Nguyễn Văn An",
      },
    ],
    actions: { sign: true, reject: true },
    ...overrides,
  };
}

describe("TestReportScreen", () => {
  beforeEach(() => {
    kept().clear();
    memoryFiles.clear();
    memoryDownloads.clear();
    jest.replaceProperty(Platform, "OS", "android");
    jest.mocked(startActivityAsync).mockClear();
    jest.mocked(router.push).mockClear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "12" });
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("downloads and opens the report PDF", async () => {
    fakeMediLab({ status: 200, body: draftReport() });
    memoryDownloads.set(`${API}/test-reports/12/pdf`, "%PDF-1.7 draft");
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-view-pdf"));

    await waitFor(() =>
      expect(startActivityAsync).toHaveBeenCalledWith("android.intent.action.VIEW", {
        data: "content:///cache/PKQ.2026.0004.pdf",
        type: "application/pdf",
        flags: 1,
      }),
    );
  });

  it("signs the report from the confirmation step and shows it read-only once issued", async () => {
    const issued = draftReport({
      status: "issued",
      status_label: "Đã phát hành",
      issued_at: "2026-11-29T09:00:00+00:00",
      candidate_id: null,
      actions: { sign: false, reject: false },
    });
    const mediLab = fakeMediLab({ status: 200, body: draftReport() }, { status: 200, body: issued });
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-sign"));
    expect(mediLab.sent).toHaveLength(1);
    await fireEvent.press(screen.getByTestId("report-confirm-sign"));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/test-reports/12/sign`,
      body: { confirmed: true, candidate_id: 7 },
    });
    expect(await screen.findByText("Đã phát hành")).toBeOnTheScreen();
    expect(screen.getByTestId("report-read-only")).toBeOnTheScreen();
  });

  it("asks for a signing code when the phone's signing window is closed, then signs", async () => {
    const issued = draftReport({
      status: "issued",
      status_label: "Đã phát hành",
      issued_at: "2026-11-29T09:00:00+00:00",
      actions: { sign: false, reject: false },
    });
    const mediLab = fakeMediLab(
      { status: 200, body: draftReport() },
      refusal(428, "confirmation_required", "Nhập mã của bộ xác thực ký để ký."),
      CONFIRMED,
      { status: 200, body: issued },
    );
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-sign"));
    await fireEvent.press(screen.getByTestId("report-confirm-sign"));
    await fireEvent.changeText(await screen.findByTestId("signing-code"), "654321");
    await fireEvent.press(screen.getByTestId("signing-code-confirm"));

    expect(await screen.findByText("Đã phát hành")).toBeOnTheScreen();
    expect(mediLab.sent.map((item) => item.url)).toEqual([
      `${API}/test-reports/12`,
      `${API}/test-reports/12/sign`,
      `${API}/signing-confirmation`,
      `${API}/test-reports/12/sign`,
    ]);
  });

  it("rejects the report with a reason and the selected results to check again", async () => {
    const rejected = draftReport({
      rejection_reason: "Kiểm tra lại mẫu trắng.",
      actions: { sign: false, reject: false },
    });
    const mediLab = fakeMediLab(
      { status: 200, body: draftReport() },
      refusal(409, "action_refused", "Hãy chọn các kết quả cần kiểm tra lại."),
      { status: 200, body: rejected },
    );
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-reject"));
    await fireEvent.changeText(screen.getByTestId("report-reject-reason"), "Kiểm tra lại mẫu trắng.");
    await fireEvent.press(screen.getByTestId("report-confirm-reject"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Hãy chọn các kết quả cần kiểm tra lại.");

    await fireEvent.press(screen.getByTestId("report-reject-result-41"));
    await fireEvent.press(screen.getByTestId("report-confirm-reject"));

    expect(mediLab.sent[2]).toMatchObject({
      method: "POST",
      url: `${API}/test-reports/12/reject`,
      body: { reason: "Kiểm tra lại mẫu trắng.", result_ids: [41] },
    });
    expect(await screen.findByTestId("report-read-only")).toBeOnTheScreen();
  });

  it("opens the linked test request and printed result", async () => {
    fakeMediLab({ status: 200, body: draftReport() });
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-open-request"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/test-requests/[id]", params: { id: "8" } });

    await fireEvent.press(screen.getByTestId("report-result-41"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/results/[id]", params: { id: "41" } });
  });
});
