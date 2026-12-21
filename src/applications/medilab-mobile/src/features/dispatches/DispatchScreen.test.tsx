import { fireEvent, screen } from "@testing-library/react-native";
import { useLocalSearchParams } from "expo-router";
import { Linking } from "react-native";

import type { SubcontractDispatch } from "../../api";
import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { DispatchScreen } from "./DispatchScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn(), replace: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

const API = "https://lab.example/medilab/api/v1";

function draftDispatch(overrides: Partial<SubcontractDispatch> = {}): SubcontractDispatch {
  return {
    id: 7,
    code: "GTP.2026.0003",
    status: "draft",
    status_label: "Nháp",
    subcontractor: {
      name: "Trung tâm Kiểm nghiệm Miền Nam",
      address: "12 Nguyễn Trãi, Quận 1",
      contact: "Trần Thị Bình",
      phone: "028 3822 1234",
    },
    courier: "Lê Văn Cường",
    carried_by_me: true,
    delivery_service: "",
    tracking_number: "",
    sent_date: null,
    expected_date: "2026-12-28",
    received_date: null,
    failure_reason: "",
    note: "",
    hand_over_refusal: "",
    samples: [
      {
        id: 31,
        code: "MAU.26.12.0005",
        sample_type: "Nước uống",
        tests: [
          {
            id: 91,
            parameter: "Asen (As)",
            method: "SMEWW 3114B",
            due_date: "2026-12-30T03:00:00+00:00",
            status: "outsourced",
            status_label: "Gửi thầu phụ",
          },
        ],
      },
    ],
    actions: { hand_over: true, report_failure: false },
    ...overrides,
  };
}

function sentDispatch(overrides: Partial<SubcontractDispatch> = {}): SubcontractDispatch {
  return draftDispatch({
    status: "sent",
    status_label: "Đã gửi",
    sent_date: "2026-12-21",
    actions: { hand_over: false, report_failure: true },
    ...overrides,
  });
}

describe("DispatchScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "7" });
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("shows the subcontractor, the samples with their tests, and calls the subcontractor", async () => {
    const openURL = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
    const mediLab = fakeMediLab({ status: 200, body: draftDispatch() });
    await renderSignedIn(<DispatchScreen />);

    expect(await screen.findByText("Trung tâm Kiểm nghiệm Miền Nam")).toBeOnTheScreen();
    expect(mediLab.sent[0]).toMatchObject({ method: "GET", url: `${API}/subcontract-dispatches/7` });
    expect(screen.getByText("12 Nguyễn Trãi, Quận 1")).toBeOnTheScreen();
    expect(screen.getByTestId("dispatch-sample-31")).toHaveTextContent(/Asen \(As\).*SMEWW 3114B/);
    expect(screen.getByTestId("dispatch-hand-over")).toBeOnTheScreen();
    expect(screen.queryByTestId("dispatch-delivery-failed")).toBeNull();

    await fireEvent.press(screen.getByTestId("dispatch-call"));
    expect(openURL).toHaveBeenCalledWith("tel:028 3822 1234");
  });

  it("offers no button without the actions and says why the draft cannot be handed over", async () => {
    fakeMediLab({
      status: 200,
      body: draftDispatch({
        hand_over_refusal: "Hãy đặt ngày hẹn trả kết quả trước khi bàn giao.",
        actions: { hand_over: false, report_failure: false },
      }),
    });
    await renderSignedIn(<DispatchScreen />);

    expect(await screen.findByTestId("dispatch-hand-over-refusal")).toHaveTextContent("Hãy đặt ngày hẹn trả kết quả trước khi bàn giao.");
    expect(screen.queryByTestId("dispatch-hand-over")).toBeNull();
    expect(screen.queryByTestId("dispatch-delivery-failed")).toBeNull();
  });

  it("hands the dispatch over to a delivery service only with its tracking number", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: draftDispatch() },
      { status: 200, body: sentDispatch({ delivery_service: "Viettel Post", tracking_number: "VTP123" }) },
    );
    await renderSignedIn(<DispatchScreen />);

    await fireEvent.press(await screen.findByTestId("dispatch-hand-over"));
    await fireEvent.changeText(screen.getByTestId("dispatch-delivery-service"), "Viettel Post");
    expect(screen.getByTestId("dispatch-tracking-required")).toBeOnTheScreen();
    expect(screen.getByTestId("dispatch-confirm-hand-over")).toBeDisabled();

    await fireEvent.changeText(screen.getByTestId("dispatch-tracking-number"), " VTP123 ");
    await fireEvent.press(screen.getByTestId("dispatch-confirm-hand-over"));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/subcontract-dispatches/7/hand-over`,
      body: { delivery_service: "Viettel Post", tracking_number: "VTP123" },
    });
    expect(await screen.findByText("Đã gửi")).toBeOnTheScreen();
    expect(screen.getByText("VTP123")).toBeOnTheScreen();
    expect(screen.getByTestId("dispatch-delivery-failed")).toBeOnTheScreen();
  });

  it("hands the dispatch over without a delivery service when the person carries it, and shows a refusal", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: draftDispatch() },
      refusal(409, "action_refused", "Chỉ nhân viên giao nhận của phiếu mới bàn giao được."),
      "unreachable",
    );
    await renderSignedIn(<DispatchScreen />);

    await fireEvent.press(await screen.findByTestId("dispatch-hand-over"));
    await fireEvent.press(screen.getByTestId("dispatch-confirm-hand-over"));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/subcontract-dispatches/7/hand-over`,
      body: {},
    });
    expect(await screen.findByText("Chỉ nhân viên giao nhận của phiếu mới bàn giao được.")).toBeOnTheScreen();

    await fireEvent.press(screen.getByTestId("dispatch-confirm-hand-over"));
    expect(await screen.findByText("Không kết nối được MediLab, nên chưa có gì thay đổi. Kiểm tra kết nối rồi thử lại.")).toBeOnTheScreen();
  });

  it("records a failed delivery only with a reason", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: sentDispatch() },
      {
        status: 200,
        body: sentDispatch({
          status: "cancelled",
          status_label: "Đã hủy",
          failure_reason: "Thầu phụ đóng cửa.",
          actions: { hand_over: false, report_failure: false },
        }),
      },
    );
    await renderSignedIn(<DispatchScreen />);

    await fireEvent.press(await screen.findByTestId("dispatch-delivery-failed"));
    expect(screen.getByTestId("dispatch-confirm-failed")).toBeDisabled();
    await fireEvent.changeText(screen.getByTestId("dispatch-failure-reason"), "  Thầu phụ đóng cửa. ");
    await fireEvent.press(screen.getByTestId("dispatch-confirm-failed"));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/subcontract-dispatches/7/delivery-failed`,
      body: { reason: "Thầu phụ đóng cửa." },
    });
    expect(await screen.findByText("Đã hủy")).toBeOnTheScreen();
    expect(screen.getByText("Thầu phụ đóng cửa.")).toBeOnTheScreen();
  });
});
