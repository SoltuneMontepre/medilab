import { fireEvent, screen } from "@testing-library/react-native";
import { launchImageLibraryAsync } from "expo-image-picker";

import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { CONFIRMED, mySignature } from "../../testing/signature";
import { MySignatureScreen } from "./MySignatureScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({ router: { push: jest.fn() }, useFocusEffect: jest.fn() }));
jest.mock("expo-image-picker", () => ({ launchImageLibraryAsync: jest.fn() }));

const API = "https://lab.example/medilab/api/v1";
const KEPT = mySignature({ image: "a2VwdA==" });

// The person draws a stroke across the signature box.
async function draw() {
  const pad = screen.getByLabelText("Vẽ chữ ký mới");
  await fireEvent(pad, "layout", { nativeEvent: { layout: { width: 300, height: 120 } } });
  await fireEvent(pad, "responderGrant", { nativeEvent: { locationX: 20, locationY: 60 } });
  await fireEvent(pad, "responderMove", { nativeEvent: { locationX: 280, locationY: 70 } });
}

describe("MySignatureScreen", () => {
  beforeEach(() => {
    kept().clear();
  });

  it("shows the signature the person keeps", async () => {
    fakeMediLab({ status: 200, body: mySignature() });
    await renderSignedIn(<MySignatureScreen />);

    expect(await screen.findByLabelText("Chữ ký đang lưu")).toBeOnTheScreen();
    expect(screen.getByRole("button", { name: "Vẽ chữ ký mới" })).toBeOnTheScreen();
    expect(screen.getByRole("button", { name: "Chọn ảnh chữ ký" })).toBeOnTheScreen();
  });

  it("keeps a signature drawn in the box while the phone's window is open", async () => {
    const mediLab = fakeMediLab({ status: 200, body: mySignature() }, { status: 200, body: KEPT });
    await renderSignedIn(<MySignatureScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Vẽ chữ ký mới" }));
    expect(screen.getByRole("button", { name: "Lưu chữ ký" })).toBeDisabled();
    await draw();
    await fireEvent.press(screen.getByRole("button", { name: "Lưu chữ ký" }));

    expect(mediLab.sent[1]).toMatchObject({ method: "PUT", url: `${API}/me/signature` });
    expect(mediLab.sent[1].body).toEqual({ image: expect.stringMatching(/^iVBORw0KGgo/) });
    expect(await screen.findByLabelText("Chữ ký đang lưu")).toBeOnTheScreen();
  });

  it("asks for a signing code before keeping a picked image while the window is closed", async () => {
    jest.mocked(launchImageLibraryAsync).mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///signature.jpg", width: 600, height: 240, base64: "/9j/4AAQ", mimeType: "image/jpeg" }],
    });
    const mediLab = fakeMediLab(
      { status: 200, body: mySignature({ confirmed_until: null }) },
      refusal(428, "confirmation_required", "Nhập mã xác thực ký để đổi chữ ký."),
      CONFIRMED,
      { status: 200, body: KEPT },
    );
    await renderSignedIn(<MySignatureScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Chọn ảnh chữ ký" }));
    expect(await screen.findByLabelText("Ảnh đã chọn")).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole("button", { name: "Lưu chữ ký" }));
    await fireEvent.changeText(await screen.findByLabelText("Mã 6 số"), "246810");
    await fireEvent.press(screen.getByRole("button", { name: "Xác nhận" }));

    expect(await screen.findByLabelText("Chữ ký đang lưu")).toBeOnTheScreen();
    expect(mediLab.sent[2]).toMatchObject({ url: `${API}/signing-confirmation`, body: { code: "246810" } });
    expect(mediLab.sent[3]).toMatchObject({ method: "PUT", body: { image: "/9j/4AAQ" } });
    expect(screen.queryByLabelText("Ảnh đã chọn")).toBeNull();
  });

  it("refuses an image over 1 MiB before sending it", async () => {
    jest.mocked(launchImageLibraryAsync).mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///large.jpg", width: 4000, height: 3000, base64: "A".repeat(1_500_000), mimeType: "image/jpeg" }],
    });
    const mediLab = fakeMediLab({ status: 200, body: mySignature() });
    await renderSignedIn(<MySignatureScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Chọn ảnh chữ ký" }));

    expect(await screen.findByText("Ảnh lớn hơn 1 MiB. Hãy chọn ảnh nhỏ hơn.")).toBeOnTheScreen();
    expect(mediLab.sent).toHaveLength(1);
  });

  it("sends a person without a signing authenticator to the web to set it up", async () => {
    fakeMediLab({ status: 200, body: mySignature({ has_authenticator: false, has_signature: false, image: null }) });
    await renderSignedIn(<MySignatureScreen />);

    expect(await screen.findByText(/Hãy cài ứng dụng xác thực ký trên MediLab bản web/)).toBeOnTheScreen();
    expect(screen.getByText(/Bạn chưa lưu chữ ký/)).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Vẽ chữ ký mới" })).toBeNull();
  });
});
