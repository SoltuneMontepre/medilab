import { fireEvent, screen } from "@testing-library/react-native";
import { useLocalSearchParams } from "expo-router";

import type { ReportDelivery, ReportDeliveryStartForm, ReportRecipient } from "../../api";
import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { ReportDeliveryScreen } from "./ReportDeliveryScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn(), replace: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

const API = "https://lab.example/medilab/api/v1";

const CUSTOMER: ReportRecipient = {
  id: 3,
  name: "Công ty Nước Uống Sạch",
  email: "",
  emailable: false,
  phone: "028 3911 2233",
  address: "5 Lê Lợi, Quận 1",
};

const CONTACT: ReportRecipient = {
  id: 4,
  name: "Phạm Thu Hà",
  email: "ha@nuocsach.vn",
  emailable: true,
  phone: "",
  address: "",
};

function waitingDelivery(overrides: Partial<ReportDelivery> = {}): ReportDelivery {
  return {
    report_id: 12,
    code: "PKQ.2026.0004",
    request: "YC.26.11.0004",
    customer: "Công ty Nước Uống Sạch",
    stage: "waiting",
    stage_label: "Đang chờ",
    method: "in_person",
    method_label: "Trực tiếp",
    note: "",
    recipient: CUSTOMER,
    pickup_at: null,
    started_at: null,
    started_by: "",
    posting_by: "",
    delivered_at: null,
    delivered_by: "",
    received_by: "",
    waiting_days: 4,
    late: true,
    start_refusal: "",
    actions: { start_delivery: true, record_delivery: false, revoke_delivery: false },
    ...overrides,
  };
}

const FORM: ReportDeliveryStartForm = {
  method: "in_person",
  recipient_id: 3,
  postal_address: "",
  recipients: [CUSTOMER, CONTACT],
};

describe("ReportDeliveryScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "12" });
  });

  it("shows the delivery and only the buttons the person has", async () => {
    const mediLab = fakeMediLab({
      status: 200,
      body: waitingDelivery({
        start_refusal: "Phiếu chờ đơn hàng được thanh toán đủ.",
        actions: { start_delivery: false, record_delivery: false, revoke_delivery: false },
      }),
    });
    await renderSignedIn(<ReportDeliveryScreen />);

    expect(await screen.findByText("Đang chờ")).toBeOnTheScreen();
    expect(mediLab.sent[0]).toMatchObject({ method: "GET", url: `${API}/test-reports/12/delivery` });
    expect(screen.getByText("Trễ hạn, chờ 4 ngày")).toBeOnTheScreen();
    expect(screen.getByTestId("delivery-start-refusal")).toHaveTextContent("Phiếu chờ đơn hàng được thanh toán đủ.");
    expect(screen.queryByTestId("delivery-start")).toBeNull();
    expect(screen.queryByTestId("delivery-record")).toBeNull();
    expect(screen.queryByTestId("delivery-revoke")).toBeNull();
  });

  it("starts an email delivery only to a recipient with a usable address", async () => {
    const sent = waitingDelivery({
      stage: "sent",
      stage_label: "Đã gửi",
      method: "email",
      method_label: "Qua email",
      recipient: CONTACT,
      actions: { start_delivery: false, record_delivery: false, revoke_delivery: false },
    });
    const mediLab = fakeMediLab({ status: 200, body: waitingDelivery() }, { status: 200, body: FORM }, { status: 200, body: sent });
    await renderSignedIn(<ReportDeliveryScreen />);

    await fireEvent.press(await screen.findByTestId("delivery-start"));
    expect(mediLab.sent[1]).toMatchObject({ method: "GET", url: `${API}/test-reports/12/delivery/start` });
    await fireEvent.press(await screen.findByTestId("delivery-method-email"));
    expect(screen.getByTestId("delivery-recipient-3")).toBeDisabled();
    expect(screen.getByText("Không có địa chỉ email gửi được phiếu.")).toBeOnTheScreen();
    expect(screen.getByTestId("delivery-confirm-start")).toBeDisabled();

    await fireEvent.press(screen.getByTestId("delivery-recipient-4"));
    await fireEvent.press(screen.getByTestId("delivery-confirm-start"));

    expect(mediLab.sent[2]).toMatchObject({
      method: "POST",
      url: `${API}/test-reports/12/delivery/start`,
      body: { method: "email", recipient_id: 4 },
    });
    expect(await screen.findByText("Đã gửi")).toBeOnTheScreen();
  });

  it("starts a delivery by post with the recipient's address", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: waitingDelivery() },
      { status: 200, body: { ...FORM, recipient_id: null } },
      { status: 200, body: waitingDelivery({ stage: "posting", stage_label: "Đang gửi bưu điện" }) },
    );
    await renderSignedIn(<ReportDeliveryScreen />);

    await fireEvent.press(await screen.findByTestId("delivery-start"));
    await fireEvent.press(await screen.findByTestId("delivery-method-post"));
    expect(screen.getByTestId("delivery-confirm-start")).toBeDisabled();
    await fireEvent.press(screen.getByTestId("delivery-recipient-3"));
    expect(screen.getByTestId("delivery-postal-address")).toHaveDisplayValue("5 Lê Lợi, Quận 1");
    await fireEvent.press(screen.getByTestId("delivery-confirm-start"));

    expect(mediLab.sent[2]).toMatchObject({
      method: "POST",
      url: `${API}/test-reports/12/delivery/start`,
      body: { method: "post", recipient_id: 3, postal_address: "5 Lê Lợi, Quận 1" },
    });
    expect(await screen.findByText("Đang gửi bưu điện")).toBeOnTheScreen();
  });

  it("starts an in-person delivery with a pickup appointment and reads the delivery again when refused", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: waitingDelivery() },
      { status: 200, body: FORM },
      refusal(409, "action_refused", "Việc giao phiếu PKQ.2026.0004 đã bắt đầu."),
      { status: 200, body: waitingDelivery({ stage: "pickup", stage_label: "Chờ khách nhận" }) },
    );
    await renderSignedIn(<ReportDeliveryScreen />);

    await fireEvent.press(await screen.findByTestId("delivery-start"));
    await fireEvent.changeText(await screen.findByTestId("delivery-pickup-at"), "2026-12-24 9");
    expect(screen.getByTestId("delivery-confirm-start")).toBeDisabled();
    await fireEvent.changeText(screen.getByTestId("delivery-pickup-at"), "2026-12-24 09:30");
    await fireEvent.press(screen.getByTestId("delivery-confirm-start"));

    expect(mediLab.sent[2]).toMatchObject({
      method: "POST",
      url: `${API}/test-reports/12/delivery/start`,
      body: { method: "in_person", recipient_id: 3, pickup_at: new Date(2026, 11, 24, 9, 30).toISOString() },
    });
    expect(await screen.findByText("Việc giao phiếu PKQ.2026.0004 đã bắt đầu.")).toBeOnTheScreen();
    expect(mediLab.sent[3]).toMatchObject({ method: "GET", url: `${API}/test-reports/12/delivery` });
    expect(await screen.findByText("Chờ khách nhận")).toBeOnTheScreen();
  });

  it("shows why the start form cannot open", async () => {
    fakeMediLab({ status: 200, body: waitingDelivery() }, refusal(409, "action_refused", "Phiếu PKQ.2026.0004 chờ thanh toán đủ."));
    await renderSignedIn(<ReportDeliveryScreen />);

    await fireEvent.press(await screen.findByTestId("delivery-start"));

    expect(await screen.findByText("Phiếu PKQ.2026.0004 chờ thanh toán đủ.")).toBeOnTheScreen();
    expect(screen.queryByTestId("delivery-confirm-start")).toBeNull();
  });

  it("records the delivery with the receiver and a valid time", async () => {
    const pickup = waitingDelivery({
      stage: "pickup",
      stage_label: "Chờ khách nhận",
      actions: { start_delivery: false, record_delivery: true, revoke_delivery: false },
    });
    const delivered = waitingDelivery({
      stage: "sent",
      stage_label: "Đã gửi",
      delivered_at: "2026-12-21T03:00:00+00:00",
      delivered_by: "Nguyễn Văn An",
      received_by: "Lê Thị Mai",
      actions: { start_delivery: false, record_delivery: false, revoke_delivery: true },
    });
    const mediLab = fakeMediLab({ status: 200, body: pickup }, { status: 200, body: delivered });
    await renderSignedIn(<ReportDeliveryScreen />);

    await fireEvent.press(await screen.findByTestId("delivery-record"));
    expect(screen.getByTestId("delivery-received-by")).toHaveDisplayValue("Công ty Nước Uống Sạch");
    await fireEvent.changeText(screen.getByTestId("delivery-received-by"), "Lê Thị Mai");
    await fireEvent.changeText(screen.getByTestId("delivery-delivered-at"), "21/12/2026");
    expect(screen.getByTestId("delivery-confirm-record")).toBeDisabled();
    await fireEvent.changeText(screen.getByTestId("delivery-delivered-at"), "2026-12-21 10:00");
    await fireEvent.press(screen.getByTestId("delivery-confirm-record"));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/test-reports/12/delivery/record`,
      body: { received_by: "Lê Thị Mai", delivered_at: new Date(2026, 11, 21, 10, 0).toISOString() },
    });
    expect(await screen.findByText("Lê Thị Mai")).toBeOnTheScreen();
    expect(screen.getByTestId("delivery-revoke")).toBeOnTheScreen();
  });

  it("revokes the delivery after a confirmation", async () => {
    const delivered = waitingDelivery({
      stage: "sent",
      stage_label: "Đã gửi",
      actions: { start_delivery: false, record_delivery: false, revoke_delivery: true },
    });
    const pickup = waitingDelivery({
      stage: "pickup",
      stage_label: "Chờ khách nhận",
      actions: { start_delivery: false, record_delivery: true, revoke_delivery: false },
    });
    const mediLab = fakeMediLab({ status: 200, body: delivered }, { status: 200, body: pickup });
    await renderSignedIn(<ReportDeliveryScreen />);

    await fireEvent.press(await screen.findByTestId("delivery-revoke"));
    expect(mediLab.sent).toHaveLength(1);
    await fireEvent.press(screen.getByTestId("delivery-confirm-revoke"));

    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: `${API}/test-reports/12/delivery/revoke` });
    expect(await screen.findByText("Chờ khách nhận")).toBeOnTheScreen();
    expect(screen.getByTestId("delivery-record")).toBeOnTheScreen();
  });
});
