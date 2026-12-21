import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { startActivityAsync } from "expo-intent-launcher";
import { router, useLocalSearchParams } from "expo-router";
import { AppState, Linking, Platform, type AppStateStatus } from "react-native";

import type { CheckedTestReport, DigitalSigningState, TestReport } from "../../api";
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
    delivery: null,
    ...overrides,
  };
}

const SMARTCA = {
  tran_code: "TX/26 12+A",
  client_id: "medilab-client",
  expires_at: new Date(Date.now() + 5 * 60_000).toISOString(),
};
const SMARTCA_LINK =
  "vnptsmartca://smartca.vnpt.vn/?action=getTransactionDetail&tranId=TX%2F26%2012%2BA&clientId=medilab-client";

function pendingReport(): TestReport {
  return draftReport({
    status: "pending_signing",
    status_label: "Chờ ký số",
    digital_signing_pending: true,
    actions: { sign: false, reject: false },
  });
}

function checkedReport(state: DigitalSigningState, message: string, report = pendingReport()): CheckedTestReport {
  return { ...report, digital_signing: { state, message } };
}

describe("TestReportScreen", () => {
  let foreground: ((state: AppStateStatus) => void)[];

  // The person comes back to the app from another one, such as VNPT SmartCA.
  async function comeBack() {
    await act(async () => foreground.forEach((listener) => listener("active")));
  }

  beforeEach(() => {
    foreground = [];
    jest.spyOn(AppState, "addEventListener").mockImplementation((_event, listener) => {
      foreground.push(listener);
      return { remove: () => foreground.splice(foreground.indexOf(listener), 1) } as never;
    });
    jest.spyOn(Linking, "canOpenURL").mockReset().mockResolvedValue(true);
    jest.spyOn(Linking, "openURL").mockReset().mockResolvedValue(undefined);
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
    expect(Linking.openURL).not.toHaveBeenCalled();
    expect(screen.queryByTestId("report-smartca-waiting")).toBeNull();
  });

  it("opens VNPT SmartCA on the transaction, then shows the report issued once confirmed there", async () => {
    const issued = draftReport({
      status: "issued",
      status_label: "Đã phát hành",
      issued_at: "2026-12-19T03:02:00+00:00",
      actions: { sign: false, reject: false },
    });
    const mediLab = fakeMediLab(
      { status: 200, body: draftReport() },
      { status: 200, body: { ...pendingReport(), smartca: SMARTCA } },
      { status: 200, body: checkedReport("signed", "Phiếu kết quả đã được ký số và phát hành.", issued) },
    );
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-sign"));
    await fireEvent.press(screen.getByTestId("report-confirm-sign"));

    expect(await screen.findByTestId("report-smartca-waiting")).toBeOnTheScreen();
    await waitFor(() => expect(Linking.openURL).toHaveBeenCalledWith(SMARTCA_LINK));
    expect(screen.queryByText("Đang chờ ký số tự động.")).toBeNull();
    expect(screen.queryByTestId("report-read-only")).toBeNull();

    await comeBack();

    expect(await screen.findByText("Phiếu kết quả đã được ký số và phát hành.")).toBeOnTheScreen();
    expect(screen.getByText("Đã phát hành")).toBeOnTheScreen();
    expect(screen.queryByTestId("report-smartca-waiting")).toBeNull();
    expect(mediLab.sent[2]).toMatchObject({ method: "POST", url: `${API}/test-reports/12/digital-signing` });
  });

  it("opens the store page when VNPT SmartCA is not installed, and keeps the report waiting", async () => {
    jest.mocked(Linking.canOpenURL).mockResolvedValue(false);
    const mediLab = fakeMediLab(
      { status: 200, body: draftReport() },
      { status: 200, body: { ...pendingReport(), smartca: SMARTCA } },
      { status: 200, body: checkedReport("waiting", "Giao dịch đang chờ xác nhận trên VNPT SmartCA.") },
    );
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-sign"));
    await fireEvent.press(screen.getByTestId("report-confirm-sign"));

    expect(await screen.findByText(/chưa cài VNPT SmartCA/)).toBeOnTheScreen();
    expect(Linking.openURL).toHaveBeenCalledWith(
      "https://play.google.com/store/apps/details?id=com.vnptit.vnpt_kyso_v2",
    );
    expect(Linking.openURL).not.toHaveBeenCalledWith(SMARTCA_LINK);

    await fireEvent.press(screen.getByTestId("report-check-signing"));

    expect(await screen.findByText("Giao dịch đang chờ xác nhận trên VNPT SmartCA.")).toBeOnTheScreen();
    expect(screen.getByTestId("report-smartca-waiting")).toBeOnTheScreen();
    expect(screen.getByTestId("report-open-smartca")).toBeOnTheScreen();
    expect(mediLab.sent.map((item) => item.url)).toEqual([
      `${API}/test-reports/12`,
      `${API}/test-reports/12/sign`,
      `${API}/test-reports/12/digital-signing`,
    ]);
  });

  it("opens the App Store page on an iPhone without VNPT SmartCA", async () => {
    jest.replaceProperty(Platform, "OS", "ios");
    jest.mocked(Linking.canOpenURL).mockResolvedValue(false);
    fakeMediLab({ status: 200, body: draftReport() }, { status: 200, body: { ...pendingReport(), smartca: SMARTCA } });
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-sign"));
    await fireEvent.press(screen.getByTestId("report-confirm-sign"));

    await waitFor(() => expect(Linking.openURL).toHaveBeenCalledWith("https://apps.apple.com/app/id1540522462"));
  });

  it.each<[DigitalSigningState, string]>([
    ["refused", "Người ký đã từ chối giao dịch trên VNPT SmartCA."],
    ["expired", "Giao dịch VNPT SmartCA đã hết hạn; MediLab sẽ ký lại tự động."],
  ])("shows a %s signing with MediLab's message and leaves the report pending", async (state, message) => {
    fakeMediLab(
      { status: 200, body: draftReport() },
      { status: 200, body: { ...pendingReport(), smartca: SMARTCA } },
      { status: 200, body: checkedReport(state, message) },
    );
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-sign"));
    await fireEvent.press(screen.getByTestId("report-confirm-sign"));
    await fireEvent.press(await screen.findByTestId("report-check-signing"));

    expect(await screen.findByTestId(`report-signing-${state}`)).toHaveTextContent(message);
    expect(screen.queryByTestId("report-smartca-waiting")).toBeNull();
    expect(screen.getByText("Chờ ký số")).toBeOnTheScreen();
    expect(screen.getByText("Đang chờ ký số tự động.")).toBeOnTheScreen();
  });

  it("hides Open SmartCA and checks the signing once its transaction expired", async () => {
    const expired = { ...SMARTCA, expires_at: "2020-01-01T00:00:00Z" };
    const mediLab = fakeMediLab(
      { status: 200, body: draftReport() },
      { status: 200, body: { ...pendingReport(), smartca: expired } },
      { status: 200, body: checkedReport("waiting", "") },
    );
    await renderSignedIn(<TestReportScreen />);

    await fireEvent.press(await screen.findByTestId("report-sign"));
    await fireEvent.press(screen.getByTestId("report-confirm-sign"));

    await waitFor(() => expect(mediLab.sent).toHaveLength(3));
    expect(mediLab.sent[2].url).toBe(`${API}/test-reports/12/digital-signing`);
    expect(screen.getByTestId("report-check-signing")).toBeOnTheScreen();
    expect(screen.queryByTestId("report-open-smartca")).toBeNull();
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

  it("shows the delivery of an issued report and opens it", async () => {
    const issued = draftReport({
      status: "delivered",
      status_label: "Đã gửi khách hàng",
      actions: { sign: false, reject: false },
      delivery: {
        report_id: 12,
        code: "PKQ.2026.0004",
        request: "YC.26.11.0004",
        customer: "Công ty Nước Uống Sạch",
        stage: "sent",
        stage_label: "Đã gửi",
        method: "email",
        method_label: "Qua email",
        note: "",
        recipient: null,
        pickup_at: null,
        started_at: "2026-12-20T02:00:00+00:00",
        started_by: "Nguyễn Văn An",
        posting_by: "",
        delivered_at: null,
        delivered_by: "",
        received_by: "",
        waiting_days: 0,
        late: false,
        start_refusal: "",
        actions: { start_delivery: false, record_delivery: false, revoke_delivery: false },
      },
    });
    fakeMediLab({ status: 200, body: issued });
    await renderSignedIn(<TestReportScreen />);

    expect(await screen.findByTestId("report-open-delivery")).toHaveTextContent(/Đã gửi · Qua email/);
    await fireEvent.press(screen.getByTestId("report-open-delivery"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/report-deliveries/[id]", params: { id: "12" } });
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
