import { fireEvent, screen } from "@testing-library/react-native";
import { router, useLocalSearchParams } from "expo-router";

import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { draftRecord } from "../../testing/handover";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { SampleAtSiteScreen } from "./SampleAtSiteScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn(), back: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

describe("SampleAtSiteScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(router.back).mockClear();
    jest.mocked(router.push).mockClear();
  });

  it("records a sample not on the record yet at the site and goes back to the task", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "12", sampleId: "60", code: "PTN.2026.0060" });
    const mediLab = fakeMediLab({ status: 200, body: draftRecord() }, { status: 200, body: draftRecord() });
    await renderSignedIn(<SampleAtSiteScreen />);

    expect((await screen.findAllByText("PTN.2026.0060"))[0]).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole("radio", { name: "Lỏng" }));
    await fireEvent.changeText(screen.getByTestId("site-quantity"), "2 chai 500 mL");
    await fireEvent.changeText(screen.getByTestId("site-count"), "2");
    await fireEvent.press(screen.getByRole("radio", { name: "Tốt" }));
    await fireEvent.press(screen.getByTestId("site-save"));

    expect(mediLab.sent[1]).toMatchObject({
      method: "PUT",
      url: "https://lab.example/medilab/api/v1/handover-records/12/samples/60",
      body: {
        physical_state: "liquid",
        quantity: "2 chai 500 mL",
        condition: "good",
        condition_note: null,
        excess_material: null,
        actual_count: 2,
      },
    });
    expect(router.back).toHaveBeenCalled();
  });

  it("fills in what was recorded and asks why a sample is not in good condition", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "12", sampleId: "51" });
    const mediLab = fakeMediLab({ status: 200, body: draftRecord() });
    await renderSignedIn(<SampleAtSiteScreen />);

    expect(await screen.findByDisplayValue("1 small head")).toBeOnTheScreen();
    expect(screen.getByRole("radio", { name: "Rắn" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Không đủ lượng" })).toBeChecked();
    await fireEvent.changeText(screen.getByTestId("site-note"), "");
    await fireEvent.press(screen.getByTestId("site-save"));

    expect(await screen.findByRole("alert")).toHaveTextContent("Hãy ghi lý do mẫu không ở tình trạng tốt.");
    expect(mediLab.sent).toHaveLength(1);
  });

  it("shows MediLab's refusal and keeps the entry", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "12", sampleId: "51" });
    fakeMediLab(
      { status: 200, body: draftRecord() },
      refusal(409, "action_refused", "PTN.2026.0051 không còn chờ bàn giao."),
    );
    await renderSignedIn(<SampleAtSiteScreen />);

    await fireEvent.press(await screen.findByTestId("site-save"));

    expect(await screen.findByText("PTN.2026.0051 không còn chờ bàn giao.")).toBeOnTheScreen();
    expect(router.back).not.toHaveBeenCalled();
    expect(screen.getByDisplayValue("1 small head")).toBeOnTheScreen();
  });

  it("opens the sample to photograph it", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "12", sampleId: "51" });
    fakeMediLab({ status: 200, body: draftRecord() });
    await renderSignedIn(<SampleAtSiteScreen />);

    await fireEvent.press(await screen.findByTestId("site-photos"));

    expect(router.push).toHaveBeenCalledWith({ pathname: "/samples/[id]", params: { id: "51" } });
  });
});
