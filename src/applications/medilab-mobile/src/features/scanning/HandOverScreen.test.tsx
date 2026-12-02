import { fireEvent, screen } from "@testing-library/react-native";

import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { sample } from "../../testing/sample";
import { HandOverScreen } from "./HandOverScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn() },
  // The screen is shown as soon as it opens.
  useFocusEffect: (effect: () => () => void) => jest.requireActual<typeof import("react")>("react").useEffect(effect, [effect]),
}));

const CHEMISTRY = { id: 3, name: "Hoá" };
const MICROBIOLOGY = { id: 4, name: "Vi sinh" };
const FIRST = sample({ handover: null, handover_departments: [CHEMISTRY, MICROBIOLOGY] });
const SECOND = sample({ id: 43, code: "PTN.2026.0043", handover: null, handover_departments: [CHEMISTRY] });

describe("HandOverScreen", () => {
  beforeEach(() => kept().clear());

  it("hands two scanned samples over to the one department that tests both", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: FIRST },
      { status: 200, body: SECOND },
      { status: 200, body: { samples: [FIRST, SECOND] } },
    );
    await renderSignedIn(<HandOverScreen />);

    const camera = await screen.findByTestId("camera");
    await fireEvent(camera, "barcodeScanned", { data: "PTN.2026.0042", type: "qr" });
    await fireEvent.changeText(screen.getByTestId("hand-over-code"), "PTN.2026.0043");
    await fireEvent.press(screen.getByTestId("hand-over-add"));

    expect(await screen.findByText("PTN.2026.0043")).toBeOnTheScreen();
    expect(screen.queryByRole("radio", { name: "Vi sinh" })).toBeNull();
    await fireEvent.press(screen.getByRole("radio", { name: "Hoá" }));
    await fireEvent.press(screen.getByTestId("hand-over"));
    await fireEvent.press(screen.getByTestId("hand-over-confirm"));

    expect(mediLab.sent[2]).toMatchObject({
      method: "POST",
      url: "https://lab.example/medilab/api/v1/sample-handovers",
      body: { sample_ids: [42, 43], department_id: 3 },
    });
    expect(await screen.findByText("Đã bàn giao 2 mẫu tới Hoá.")).toBeOnTheScreen();
    expect(screen.getByText("Chưa quét mẫu nào.")).toBeOnTheScreen();
  });

  it("says which sample was added and lists the samples above the code entry", async () => {
    fakeMediLab({ status: 200, body: FIRST });
    await renderSignedIn(<HandOverScreen />);

    await fireEvent.changeText(await screen.findByTestId("hand-over-code"), "PTN.2026.0042");
    await fireEvent.press(screen.getByTestId("hand-over-add"));

    expect(await screen.findByTestId("hand-over-notice")).toHaveTextContent("Đã thêm PTN.2026.0042.");
    const tree = JSON.stringify(screen.toJSON());
    expect(tree.indexOf("hand-over-remove-42")).toBeGreaterThan(-1);
    expect(tree.indexOf("hand-over-remove-42")).toBeLessThan(tree.indexOf("hand-over-code"));
    expect(tree.indexOf("hand-over-department")).toBeLessThan(tree.indexOf("hand-over-code"));
  });

  it("refuses a sample whose label was not printed", async () => {
    const mediLab = fakeMediLab({ status: 200, body: sample({ label_printed: false }) });
    await renderSignedIn(<HandOverScreen />);

    await fireEvent.changeText(await screen.findByTestId("hand-over-code"), "PTN.2026.0042");
    await fireEvent.press(screen.getByTestId("hand-over-add"));

    expect(await screen.findByTestId("hand-over-notice")).toHaveTextContent(/Chưa in tem cho PTN.2026.0042/);
    expect(screen.getByText("Chưa quét mẫu nào.")).toBeOnTheScreen();
    expect(mediLab.sent).toHaveLength(1);
  });

  it("shows MediLab's refusal of the handover and keeps the samples", async () => {
    fakeMediLab(
      { status: 200, body: SECOND },
      refusal(409, "action_refused", "PTN.2026.0043 đã được bàn giao tới Hoá."),
    );
    await renderSignedIn(<HandOverScreen />);

    await fireEvent.changeText(await screen.findByTestId("hand-over-code"), "PTN.2026.0043");
    await fireEvent.press(screen.getByTestId("hand-over-add"));
    await fireEvent.press(await screen.findByRole("radio", { name: "Hoá" }));
    await fireEvent.press(screen.getByTestId("hand-over"));
    await fireEvent.press(screen.getByTestId("hand-over-confirm"));

    expect(await screen.findByText("PTN.2026.0043 đã được bàn giao tới Hoá.")).toBeOnTheScreen();
    expect(screen.getByText("PTN.2026.0043")).toBeOnTheScreen();
  });
});
