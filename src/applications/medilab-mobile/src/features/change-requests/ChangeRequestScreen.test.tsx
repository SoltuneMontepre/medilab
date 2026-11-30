import { fireEvent, screen } from "@testing-library/react-native";
import { router, useLocalSearchParams } from "expo-router";

import type { ChangeRequest } from "../../api";
import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { CONFIRMED } from "../../testing/signature";
import { ChangeRequestScreen } from "./ChangeRequestScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn(), replace: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

const API = "https://lab.example/medilab/api/v1";

function openChange(overrides: Partial<ChangeRequest> = {}): ChangeRequest {
  return {
    id: 21,
    code: "YCTD.2026.0001",
    document_name: "PTN.26.11.0001 – pH (v1)",
    requested_change: "Đổi giá trị pH từ 7,2 sang 7,4.",
    reason: "Ghi nhầm dòng nhật ký máy đo pH.",
    requested_by: "Nguyễn Văn An",
    requested_at: "2026-11-29T08:30:00+00:00",
    status: "requested",
    status_label: "Chờ duyệt",
    rejection_reason: "",
    document: { model: "medilab.test.result", id: 55, code: "PTN.26.11.0001", screen: "test_result" },
    new_document: null,
    actions: { sign: true, reject: true },
    ...overrides,
  };
}

describe("ChangeRequestScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(router.push).mockClear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "21" });
  });

  it("approves the change request from confirmation and links to the new version", async () => {
    const applied = openChange({
      status: "applied",
      status_label: "Đã áp dụng",
      new_document: { model: "medilab.test.result", id: 56, code: "PTN.26.11.0001", screen: "test_result" },
      actions: { sign: false, reject: false },
    });
    const mediLab = fakeMediLab({ status: 200, body: openChange() }, { status: 200, body: applied });
    await renderSignedIn(<ChangeRequestScreen />);

    await fireEvent.press(await screen.findByTestId("change-request-approve"));
    await fireEvent.press(screen.getByTestId("change-request-confirm-approve"));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/change-requests/21/sign`,
      body: { confirmed: true },
    });
    expect(await screen.findByText("Đã áp dụng")).toBeOnTheScreen();
    await fireEvent.press(screen.getByTestId("change-request-open-new"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/results/[id]", params: { id: "56" } });
  });

  it("asks for a signing code when the phone's signing window is closed, then approves", async () => {
    const applied = openChange({
      status: "applied",
      status_label: "Đã áp dụng",
      new_document: { model: "medilab.test.result", id: 56, code: "PTN.26.11.0001", screen: "test_result" },
      actions: { sign: false, reject: false },
    });
    const mediLab = fakeMediLab(
      { status: 200, body: openChange() },
      refusal(428, "confirmation_required", "Nhập mã của bộ xác thực ký để ký."),
      CONFIRMED,
      { status: 200, body: applied },
    );
    await renderSignedIn(<ChangeRequestScreen />);

    await fireEvent.press(await screen.findByTestId("change-request-approve"));
    await fireEvent.press(screen.getByTestId("change-request-confirm-approve"));
    await fireEvent.changeText(await screen.findByTestId("signing-code"), "654321");
    await fireEvent.press(screen.getByTestId("signing-code-confirm"));

    expect(await screen.findByText("Đã áp dụng")).toBeOnTheScreen();
    expect(mediLab.sent.map((item) => item.url)).toEqual([
      `${API}/change-requests/21`,
      `${API}/change-requests/21/sign`,
      `${API}/signing-confirmation`,
      `${API}/change-requests/21/sign`,
    ]);
  });

  it("rejects the change request with a reason", async () => {
    const rejected = openChange({
      status: "rejected",
      status_label: "Bị từ chối",
      rejection_reason: "Nhật ký gốc ghi đúng 7,2.",
      actions: { sign: false, reject: false },
    });
    const mediLab = fakeMediLab(
      { status: 200, body: openChange() },
      refusal(409, "action_refused", "Từ chối cần có lý do."),
      { status: 200, body: rejected },
    );
    await renderSignedIn(<ChangeRequestScreen />);

    await fireEvent.press(await screen.findByTestId("change-request-reject"));
    await fireEvent.press(screen.getByTestId("change-request-confirm-reject"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Từ chối cần có lý do.");

    await fireEvent.changeText(screen.getByTestId("change-request-reject-reason"), "Nhật ký gốc ghi đúng 7,2.");
    await fireEvent.press(screen.getByTestId("change-request-confirm-reject"));

    expect(mediLab.sent[2]).toMatchObject({
      method: "POST",
      url: `${API}/change-requests/21/reject`,
      body: { reason: "Nhật ký gốc ghi đúng 7,2." },
    });
    expect(await screen.findByText("Bị từ chối")).toBeOnTheScreen();
  });
});
