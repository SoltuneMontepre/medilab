import { fireEvent, screen, within } from "@testing-library/react-native";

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
const LEAD_PORTION = sample({
  handover: null,
  handover_departments: [CHEMISTRY],
  portion: { code: "PTN.2026.0042-1", department: CHEMISTRY, tests: ["Lead (Pb)", "Cadmium (Cd)"], own: false },
});
const COLIFORM_PORTION = sample({
  handover: null,
  handover_departments: [MICROBIOLOGY],
  portion: { code: "PTN.2026.0042-2", department: MICROBIOLOGY, tests: ["Coliforms"], own: false },
});

async function type(code: string) {
  await fireEvent.changeText(await screen.findByTestId("hand-over-code"), code);
  await fireEvent.press(screen.getByTestId("hand-over-add"));
  await screen.findByText(`Đã thêm ${code}.`);
}

async function handOver(departmentId: number) {
  await fireEvent.press(screen.getByTestId(`hand-over-${departmentId}`));
  await fireEvent.press(screen.getByTestId("hand-over-confirm"));
}

describe("HandOverScreen", () => {
  beforeEach(() => kept().clear());

  it("hands a sample over to the one department that tests it without choosing it", async () => {
    const mediLab = fakeMediLab({ status: 200, body: SECOND }, { status: 200, body: { samples: [{ ...SECOND, handover_departments: [] }] } });
    await renderSignedIn(<HandOverScreen />);

    const camera = await screen.findByTestId("camera");
    await fireEvent(camera, "barcodeScanned", { data: "PTN.2026.0043", type: "qr" });

    const group = await screen.findByTestId("hand-over-group-3");
    expect(within(group).getByText("Hoá (1)")).toBeOnTheScreen();
    expect(within(group).getByRole("button", { name: "Bàn giao 1 mẫu cho Hoá" })).toBeOnTheScreen();
    await handOver(3);

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: "https://lab.example/medilab/api/v1/sample-handovers",
      body: { department_id: 3, codes: ["PTN.2026.0043"] },
    });
    expect(await screen.findByTestId("hand-over-notice")).toHaveTextContent(
      "Đã bàn giao 1 mẫu cho Hoá. Không còn phòng ban nào để bàn giao PTN.2026.0043.",
    );
    expect(screen.getByText("Chưa quét mẫu nào.")).toBeOnTheScreen();
  });

  it("hands a portion over to its own department by its code", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: COLIFORM_PORTION },
      { status: 200, body: { samples: [{ ...FIRST, handover_departments: [CHEMISTRY] }] } },
    );
    await renderSignedIn(<HandOverScreen />);

    await type("PTN.2026.0042-2");

    const group = screen.getByTestId("hand-over-group-4");
    expect(within(group).getByText("PTN.2026.0042-2")).toBeOnTheScreen();
    expect(within(group).getByText("Coliforms")).toBeOnTheScreen();
    expect(screen.queryByTestId("hand-over-group-3")).toBeNull();
    await handOver(4);

    expect(mediLab.sent[1].body).toEqual({ department_id: 4, codes: ["PTN.2026.0042-2"] });
    expect(await screen.findByTestId("hand-over-notice")).toHaveTextContent(/^Đã bàn giao 1 mẫu cho Vi sinh\.$/);
    expect(screen.getByText("Chưa quét mẫu nào.")).toBeOnTheScreen();
  });

  it("groups labels by department and keeps the other group after one is handed over", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: LEAD_PORTION },
      { status: 200, body: SECOND },
      { status: 200, body: COLIFORM_PORTION },
      {
        status: 200,
        body: {
          samples: [
            { ...FIRST, handover_departments: [MICROBIOLOGY] },
            { ...SECOND, handover_departments: [] },
          ],
        },
      },
    );
    await renderSignedIn(<HandOverScreen />);

    await type("PTN.2026.0042-1");
    await type("PTN.2026.0043");
    await type("PTN.2026.0042-2");

    const chemistry = screen.getByTestId("hand-over-group-3");
    expect(within(chemistry).getByText("Hoá (2)")).toBeOnTheScreen();
    expect(within(chemistry).getByText("Lead (Pb), Cadmium (Cd)")).toBeOnTheScreen();
    expect(within(screen.getByTestId("hand-over-group-4")).getByText("Vi sinh (1)")).toBeOnTheScreen();
    await handOver(3);

    expect(mediLab.sent[3].body).toEqual({ department_id: 3, codes: ["PTN.2026.0042-1", "PTN.2026.0043"] });
    expect(await screen.findByText(/^Đã bàn giao 2 mẫu cho Hoá\./)).toBeOnTheScreen();
    expect(screen.queryByTestId("hand-over-group-3")).toBeNull();
    expect(within(screen.getByTestId("hand-over-group-4")).getByText("PTN.2026.0042-2")).toBeOnTheScreen();
  });

  it("counts two portions of one sample for one department as one sample", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: LEAD_PORTION },
      {
        status: 200,
        body: {
          ...LEAD_PORTION,
          portion: { code: "PTN.2026.0042-3", department: CHEMISTRY, tests: ["Moisture"], own: false },
        },
      },
      { status: 200, body: { samples: [{ ...FIRST, handover_departments: [MICROBIOLOGY] }] } },
    );
    await renderSignedIn(<HandOverScreen />);

    await type("PTN.2026.0042-1");
    await type("PTN.2026.0042-3");

    const chemistry = screen.getByTestId("hand-over-group-3");
    expect(within(chemistry).getByText("Hoá (2)")).toBeOnTheScreen();
    expect(within(chemistry).getByRole("button", { name: "Bàn giao 1 mẫu cho Hoá" })).toBeOnTheScreen();
    await handOver(3);

    expect(mediLab.sent[2].body).toEqual({ department_id: 3, codes: ["PTN.2026.0042-1", "PTN.2026.0042-3"] });
    expect(await screen.findByTestId("hand-over-notice")).toHaveTextContent(/^Đã bàn giao 1 mẫu cho Hoá\.$/);
  });

  it("lists a sample two departments test under both and keeps it for the other after one handover", async () => {
    fakeMediLab({ status: 200, body: FIRST }, { status: 200, body: { samples: [{ ...FIRST, handover_departments: [MICROBIOLOGY] }] } });
    await renderSignedIn(<HandOverScreen />);

    await type("PTN.2026.0042");

    expect(within(screen.getByTestId("hand-over-group-3")).getByText("Cũng giao cho: Vi sinh")).toBeOnTheScreen();
    expect(within(screen.getByTestId("hand-over-group-4")).getByText("Cũng giao cho: Hoá")).toBeOnTheScreen();
    await handOver(3);

    expect(await screen.findByText("Đã bàn giao 1 mẫu cho Hoá.")).toBeOnTheScreen();
    expect(screen.queryByTestId("hand-over-group-3")).toBeNull();
    const microbiology = screen.getByTestId("hand-over-group-4");
    expect(within(microbiology).getByText("PTN.2026.0042")).toBeOnTheScreen();
    expect(within(microbiology).queryByText(/Cũng giao cho/)).toBeNull();
  });

  it("removes a label from every department it was listed under", async () => {
    fakeMediLab({ status: 200, body: FIRST });
    await renderSignedIn(<HandOverScreen />);

    await type("PTN.2026.0042");
    await fireEvent.press(screen.getByTestId("hand-over-remove-4-PTN.2026.0042"));

    expect(screen.queryByTestId("hand-over-group-3")).toBeNull();
    expect(screen.queryByTestId("hand-over-group-4")).toBeNull();
    expect(screen.getByText("Chưa quét mẫu nào.")).toBeOnTheScreen();
  });

  it("lists the scanned labels above the code entry and ignores a label scanned again", async () => {
    const mediLab = fakeMediLab({ status: 200, body: FIRST });
    await renderSignedIn(<HandOverScreen />);

    await type("PTN.2026.0042");
    await fireEvent.changeText(screen.getByTestId("hand-over-code"), "PTN.2026.0042");
    await fireEvent.press(screen.getByTestId("hand-over-add"));

    expect(mediLab.sent).toHaveLength(1);
    const tree = JSON.stringify(screen.toJSON());
    expect(tree.indexOf("hand-over-group-3")).toBeGreaterThan(-1);
    expect(tree.indexOf("hand-over-group-3")).toBeLessThan(tree.indexOf("hand-over-code"));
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

  it("shows MediLab's refusal of the handover and keeps the labels", async () => {
    fakeMediLab({ status: 200, body: SECOND }, refusal(409, "action_refused", "PTN.2026.0043 đã được bàn giao tới Hoá."));
    await renderSignedIn(<HandOverScreen />);

    await type("PTN.2026.0043");
    await handOver(3);

    expect(await screen.findByText("PTN.2026.0043 đã được bàn giao tới Hoá.")).toBeOnTheScreen();
    expect(within(screen.getByTestId("hand-over-group-3")).getByText("PTN.2026.0043")).toBeOnTheScreen();
  });
});
