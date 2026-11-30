import { fireEvent, screen } from "@testing-library/react-native";
import { router } from "expo-router";

import type { CalendarEvent } from "../../api";
import { fakeMediLab, kept } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { CalendarScreen } from "./CalendarScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn(), replace: jest.fn() },
  useFocusEffect: jest.fn(),
}));

const EVENTS: CalendarEvent[] = [
  {
    id: 1,
    name: "Chuẩn bị dung dịch chuẩn",
    start: "2026-11-29T08:00:00+00:00",
    stop: "2026-11-29T09:00:00+00:00",
    allday: false,
    location: "",
    kind: "task",
    document: { model: "medilab.task", id: 33, code: "", screen: "task" },
  },
  {
    id: 2,
    name: "AAS-01 Chạy mẫu Chì",
    start: "2026-11-29T10:00:00+00:00",
    stop: "2026-11-29T11:30:00+00:00",
    allday: false,
    location: "Phòng AAS",
    kind: "machine_booking",
    document: { model: "medilab.sample.test", id: 91, code: "PTN.26.11.0001", screen: "sample_test" },
  },
  {
    id: 3,
    name: "Họp rà soát chất lượng",
    start: "2026-11-29T14:00:00+00:00",
    stop: "2026-11-29T15:00:00+00:00",
    allday: false,
    location: "Phòng họp A",
    kind: "location_booking",
    document: null,
  },
];

describe("CalendarScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(router.push).mockClear();
  });

  it("shows the day's events, switches to week view and opens linked tasks and sample tests", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: { events: EVENTS } },
      { status: 200, body: { events: EVENTS } },
      { status: 200, body: { events: [] } },
    );
    await renderSignedIn(<CalendarScreen />);

    expect(await screen.findByText("Chuẩn bị dung dịch chuẩn")).toBeOnTheScreen();
    expect(screen.getByText("AAS-01 Chạy mẫu Chì")).toBeOnTheScreen();
    expect(screen.getByText("Họp rà soát chất lượng")).toBeOnTheScreen();

    await fireEvent.press(screen.getByTestId("calendar-event-1"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/tasks/[id]", params: { id: "33" } });

    await fireEvent.press(screen.getByTestId("calendar-event-2"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/sample-tests/[id]", params: { id: "91" } });

    await fireEvent.press(screen.getByTestId("list-week"));
    expect(await screen.findByText("AAS-01 Chạy mẫu Chì")).toBeOnTheScreen();
    expect(mediLab.sent).toHaveLength(2);

    await fireEvent.press(screen.getByTestId("calendar-next"));
    expect(await screen.findByText("Không có sự kiện nào trong tuần này.")).toBeOnTheScreen();
  });
});
