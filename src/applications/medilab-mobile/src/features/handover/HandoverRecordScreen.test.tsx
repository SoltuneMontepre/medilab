import { fireEvent, screen } from "@testing-library/react-native";
import { router, useLocalSearchParams } from "expo-router";

import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { draftRecord, signedRecord } from "../../testing/handover";
import { memoryFiles } from "../../testing/memoryFiles";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { CONFIRMED, mySignature } from "../../testing/signature";
import { HandoverRecordScreen } from "./HandoverRecordScreen";
import { keepSignature } from "./signatureQueue";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

const API = "https://lab.example/medilab/api/v1";
const UNSENT = "Chữ ký của khách hàng chưa được gửi.";
const TOKEN = "t0k3n";
// The record as the PDF that will be issued, which the customer reads before signing.
const PREVIEW = { status: 200, body: { token: TOKEN, pdf: "JVBERi0xLjQ=" } };

// The customer scrolls the record's PDF to its end.
async function readToEnd() {
  await fireEvent(await screen.findByTestId("webview"), "message", { nativeEvent: { data: "end" } });
}

// The customer draws a stroke across the signature pad.
async function sign() {
  const pad = screen.getByLabelText("Khung chữ ký");
  await fireEvent(pad, "layout", { nativeEvent: { layout: { width: 300, height: 120 } } });
  await fireEvent(pad, "responderGrant", { nativeEvent: { locationX: 20, locationY: 60 } });
  await fireEvent(pad, "responderMove", { nativeEvent: { locationX: 280, locationY: 70 } });
}

describe("HandoverRecordScreen", () => {
  beforeEach(() => {
    kept().clear();
    memoryFiles.clear();
    jest.mocked(router.push).mockClear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "12" });
  });

  it("has the customer read the samples, sign by hand and confirm, after which the record is only shown", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: draftRecord() },
      PREVIEW,
      { status: 200, body: mySignature() },
      { status: 200, body: signedRecord() },
    );
    await renderSignedIn(<HandoverRecordScreen />);

    expect(await screen.findByText("PTN.2026.0051 – Bắp cải lô A")).toBeOnTheScreen();
    expect(await screen.findByText("Khách hàng đọc biên bản đến cuối trang để có thể ký.")).toBeOnTheScreen();
    expect(screen.getByRole("button", { name: "Cho khách hàng ký" })).toBeDisabled();
    await readToEnd();
    expect(screen.getByText("Khách hàng đã đọc đến cuối biên bản.")).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole("button", { name: "Cho khách hàng ký" }));
    expect(screen.getByRole("button", { name: "Tiếp tục" })).toBeDisabled();
    await sign();
    await fireEvent.press(screen.getByRole("button", { name: "Tiếp tục" }));
    expect(screen.getByText(/Trần Văn Bình xác nhận đã giao các mẫu ghi trong biên bản BBGN.2026.0004/)).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole("button", { name: "Xác nhận và ký" }));

    expect(mediLab.sent[2]).toMatchObject({ method: "GET", url: `${API}/me/signature` });
    expect(mediLab.sent[3]).toMatchObject({ method: "POST", url: `${API}/handover-records/12/sign` });
    expect(mediLab.sent[3].body).toEqual({
      signature: expect.stringMatching(/^iVBORw0KGgo/),
      confirmed: true,
      preview_token: TOKEN,
    });
    expect(await screen.findByText("Pixel 8")).toBeOnTheScreen();
    expect(screen.getByText("Khách hàng đã ký biên bản này, nên bạn chỉ xem được.")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Cho khách hàng ký" })).toBeNull();
    expect(memoryFiles.size).toBe(0);
  });

  it("shows the signature box and its buttons in place of the record, however long, while the customer signs", async () => {
    fakeMediLab({ status: 200, body: draftRecord() },
      PREVIEW, { status: 200, body: mySignature() });
    await renderSignedIn(<HandoverRecordScreen />);

    await readToEnd();
    await fireEvent.press(await screen.findByRole("button", { name: "Cho khách hàng ký" }));

    expect(screen.queryByText("PTN.2026.0051 – Bắp cải lô A")).toBeNull();
    expect(screen.getByLabelText("Khung chữ ký")).toBeOnTheScreen();
    expect(screen.getByRole("button", { name: "Ký lại" })).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole("button", { name: "Huỷ" }));
    expect(screen.getByText("PTN.2026.0051 – Bắp cải lô A")).toBeOnTheScreen();
  });

  it("keeps a signature MediLab did not get on the phone and sends it again", async () => {
    const mediLab = fakeMediLab({ status: 200, body: draftRecord() },
      PREVIEW, { status: 200, body: mySignature() }, "unreachable");
    await renderSignedIn(<HandoverRecordScreen />);

    await readToEnd();
    await fireEvent.press(await screen.findByRole("button", { name: "Cho khách hàng ký" }));
    await sign();
    await fireEvent.press(screen.getByRole("button", { name: "Tiếp tục" }));
    await fireEvent.press(screen.getByRole("button", { name: "Xác nhận và ký" }));

    expect(await screen.findByText(UNSENT)).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Cho khách hàng ký" })).toBeNull();
    const signature = mediLab.sent[3].body;
    mediLab.plan({ status: 200, body: signedRecord() });
    await fireEvent.press(screen.getByRole("button", { name: "Gửi chữ ký" }));

    expect(mediLab.sent[4].body).toEqual(signature);
    expect(await screen.findByText("Pixel 8")).toBeOnTheScreen();
    expect(screen.queryByText(UNSENT)).toBeNull();
  });

  it("discards a signature kept on the phone", async () => {
    await keepSignature(12, "iVBORw0KGgo=", TOKEN);
    fakeMediLab({ status: 200, body: draftRecord() }, PREVIEW);
    await renderSignedIn(<HandoverRecordScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Bỏ chữ ký" }));

    expect(screen.queryByText(UNSENT)).toBeNull();
    expect(screen.getByRole("button", { name: "Cho khách hàng ký" })).toBeOnTheScreen();
    expect(memoryFiles.size).toBe(0);
  });

  it("shows MediLab's refusal and keeps the signature", async () => {
    fakeMediLab(
      { status: 200, body: draftRecord() },
      PREVIEW,
      { status: 200, body: mySignature() },
      refusal(409, "action_refused", "Biên bản giao nhận mẫu BBGN.2026.0004 đã được ký."),
    );
    await renderSignedIn(<HandoverRecordScreen />);

    await readToEnd();
    await fireEvent.press(await screen.findByRole("button", { name: "Cho khách hàng ký" }));
    await sign();
    await fireEvent.press(screen.getByRole("button", { name: "Tiếp tục" }));
    await fireEvent.press(screen.getByRole("button", { name: "Xác nhận và ký" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Biên bản giao nhận mẫu BBGN.2026.0004 đã được ký.");
    expect(screen.getByText(UNSENT)).toBeOnTheScreen();
  });

  it("only shows a record the person may not have signed", async () => {
    fakeMediLab({ status: 200, body: draftRecord({ can_sign: false }) });
    await renderSignedIn(<HandoverRecordScreen />);

    expect(await screen.findByRole("header", { name: "BBGN.2026.0004" })).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Cho khách hàng ký" })).toBeNull();
  });

  it("asks the staff member for a signing code before the customer signs while the phone's window is closed", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: draftRecord() },
      PREVIEW,
      { status: 200, body: mySignature({ confirmed_until: null }) },
      refusal(422, "invalid_code", "Mã sai hoặc đã hết hạn."),
      CONFIRMED,
    );
    await renderSignedIn(<HandoverRecordScreen />);

    await readToEnd();
    await fireEvent.press(await screen.findByRole("button", { name: "Cho khách hàng ký" }));
    expect(screen.queryByLabelText("Khung chữ ký")).toBeNull();
    expect(screen.getByRole("button", { name: "Xác nhận" })).toBeDisabled();
    await fireEvent.changeText(screen.getByLabelText("Mã 6 số"), "111111");
    await fireEvent.press(screen.getByRole("button", { name: "Xác nhận" }));
    expect(await screen.findByText("Mã sai hoặc đã hết hạn.")).toBeOnTheScreen();
    await fireEvent.changeText(screen.getByLabelText("Mã 6 số"), "123 456");
    await fireEvent.press(screen.getByRole("button", { name: "Xác nhận" }));

    expect(mediLab.sent[4]).toMatchObject({ method: "POST", url: `${API}/signing-confirmation` });
    expect(mediLab.sent[4].body).toEqual({ code: "123456" });
    expect(await screen.findByLabelText("Khung chữ ký")).toBeOnTheScreen();
  });

  it("sends the signature again once the staff member enters a code, when the window closed meanwhile", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: draftRecord() },
      PREVIEW,
      { status: 200, body: mySignature() },
      refusal(428, "confirmation_required", "Nhập mã xác thực ký trước khi khách hàng ký."),
      CONFIRMED,
      { status: 200, body: signedRecord() },
    );
    await renderSignedIn(<HandoverRecordScreen />);

    await readToEnd();
    await fireEvent.press(await screen.findByRole("button", { name: "Cho khách hàng ký" }));
    await sign();
    await fireEvent.press(screen.getByRole("button", { name: "Tiếp tục" }));
    await fireEvent.press(screen.getByRole("button", { name: "Xác nhận và ký" }));
    await fireEvent.changeText(await screen.findByLabelText("Mã 6 số"), "123456");
    await fireEvent.press(screen.getByRole("button", { name: "Xác nhận" }));

    expect(await screen.findByText("Pixel 8")).toBeOnTheScreen();
    expect(mediLab.sent[5]).toMatchObject({ method: "POST", url: `${API}/handover-records/12/sign` });
    expect(mediLab.sent[5].body).toEqual(mediLab.sent[3].body);
    expect(memoryFiles.size).toBe(0);
  });

  it("drops a kept signature once the record is signed", async () => {
    await keepSignature(12, "iVBORw0KGgo=", TOKEN);
    fakeMediLab({ status: 200, body: signedRecord() });
    await renderSignedIn(<HandoverRecordScreen />);

    expect(await screen.findByText("Pixel 8")).toBeOnTheScreen();
    expect(screen.queryByText(UNSENT)).toBeNull();
    expect(memoryFiles.size).toBe(0);
  });

  it("refuses handing the phone to the customer when the staff member lacks an authenticator or signature", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: draftRecord() },
      PREVIEW,
      { status: 200, body: mySignature({ has_authenticator: false, has_signature: false, image: null, confirmed_until: null }) },
      { status: 200, body: mySignature({ has_authenticator: true, has_signature: false, image: null, confirmed_until: null }) },
    );
    await renderSignedIn(<HandoverRecordScreen />);

    await readToEnd();
    await fireEvent.press(await screen.findByRole("button", { name: "Cho khách hàng ký" }));
    expect(screen.queryByLabelText("Khung chữ ký")).toBeNull();
    expect(screen.queryByLabelText("Mã 6 số")).toBeNull();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Bạn cần cài ứng dụng xác thực ký và lưu chữ ký của mình trước khi cho khách hàng ký.",
    );

    await fireEvent.press(screen.getByRole("button", { name: "Cho khách hàng ký" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Bạn cần lưu chữ ký của mình trước khi cho khách hàng ký.",
    );
    await fireEvent.press(screen.getByRole("button", { name: "Mở Chữ ký của tôi" }));

    expect(router.push).toHaveBeenCalledWith("/my-signature");
    expect(mediLab.sent).toHaveLength(4);
  });

  it("corrects a signed record of the trip by opening its draft correction, whose samples staff record again", async () => {
    const correction = draftRecord({ id: 13, code: "BBGN.2026.0005", corrected_record: { id: 12, code: "BBGN.2026.0004" } });
    const mediLab = fakeMediLab({ status: 200, body: signedRecord({ can_correct: true }) }, { status: 200, body: correction });
    await renderSignedIn(<HandoverRecordScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Sửa biên bản" }));

    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: `${API}/handover-records/12/correct` });
    expect(router.push).toHaveBeenCalledWith({ pathname: "/handover-records/[id]", params: { id: "13" } });
  });

  it("names the record a draft correction corrects and opens each of its samples to record again", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "13" });
    fakeMediLab(
      { status: 200, body: draftRecord({ id: 13, code: "BBGN.2026.0005", corrected_record: { id: 12, code: "BBGN.2026.0004" } }) },
      PREVIEW,
    );
    await renderSignedIn(<HandoverRecordScreen />);

    expect(await screen.findByText("Biên bản được sửa")).toBeOnTheScreen();
    expect(screen.getByText("BBGN.2026.0004")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Sửa biên bản" })).toBeNull();
    await fireEvent.press(screen.getByRole("button", { name: "Ghi nhận PTN.2026.0051 tại nơi lấy mẫu" }));

    expect(router.push).toHaveBeenCalledWith({
      pathname: "/handover-records/[id]/samples/[sampleId]",
      params: { id: "13", sampleId: "51", code: "PTN.2026.0051" },
    });
  });

  it("offers no correction of a signed record the person may not correct", async () => {
    fakeMediLab({ status: 200, body: signedRecord() });
    await renderSignedIn(<HandoverRecordScreen />);

    expect(await screen.findByText("Pixel 8")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Sửa biên bản" })).toBeNull();
  });
});
