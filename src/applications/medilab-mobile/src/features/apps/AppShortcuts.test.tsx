import { fireEvent, screen } from "@testing-library/react-native";
import { router } from "expo-router";

import type { Waiting } from "../../api";
import { PersonProvider } from "../../person";
import { fakeMediLab, kept } from "../../testing/fakeMediLab";
import { modules, person } from "../../testing/home";
import { renderApp } from "../../testing/renderApp";
import { AppShortcuts } from "./AppShortcuts";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({ router: { push: jest.fn() }, useFocusEffect: jest.fn() }));

let mockWaiting: Waiting | null = null;
jest.mock("../../badges", () => ({ useBadges: () => ({ waiting: mockWaiting }) }));

const SALES = { create_tasks: false, assign_tasks: false, take_support_requests: true };

function renderShortcuts() {
  return renderApp(
    <PersonProvider>
      <AppShortcuts />
    </PersonProvider>,
  );
}

describe("AppShortcuts", () => {
  beforeEach(() => {
    kept().clear();
    kept().set("medilab.device_key", "device-key");
    jest.mocked(router.push).mockClear();
    mockWaiting = null;
  });

  it("opens the calendar for every signed-in person", async () => {
    fakeMediLab(...person());
    await renderShortcuts();

    await fireEvent.press(await screen.findByRole("button", { name: "Lịch" }));
    expect(router.push).toHaveBeenCalledWith("/calendar");
  });

  it("opens the results, reports and change requests waiting for those who sign them", async () => {
    fakeMediLab(...person({ sign_results: true, sign_reports: true, sign_change_requests: true }));
    await renderShortcuts();

    await fireEvent.press(await screen.findByRole("button", { name: "Ký kết quả" }));
    expect(router.push).toHaveBeenLastCalledWith("/results");
    await fireEvent.press(screen.getByRole("button", { name: "Ký phiếu KQ" }));
    expect(router.push).toHaveBeenLastCalledWith("/test-reports");
    await fireEvent.press(screen.getByRole("button", { name: "Duyệt thay đổi" }));
    expect(router.push).toHaveBeenLastCalledWith("/change-requests");
  });

  it("opens the handover records to those who read them", async () => {
    fakeMediLab(...person({ read_handover_records: true }));
    await renderShortcuts();

    await fireEvent.press(await screen.findByRole("button", { name: "Biên bản giao nhận" }));
    expect(router.push).toHaveBeenCalledWith("/handover-records");
  });

  it("offers the support requests to those who handle them with E-commerce installed", async () => {
    fakeMediLab(...person(SALES, modules("sol_commerce")));
    await renderShortcuts();

    await fireEvent.press(await screen.findByRole("button", { name: "Hỗ trợ" }));
    expect(router.push).toHaveBeenCalledWith("/support");
  });

  it("shows no restricted apps the person may not use, such as support requests without E-commerce", async () => {
    fakeMediLab(...person(SALES));
    await renderShortcuts();

    expect(await screen.findByRole("button", { name: "Lịch" })).toBeOnTheScreen();
    for (const name of ["Hỗ trợ", "Ký kết quả", "Ký phiếu KQ", "Duyệt thay đổi", "Biên bản giao nhận"]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
  });

  it("counts the documents waiting in each app, and counts no more than 99", async () => {
    mockWaiting = { results: 0, test_reports: 120, change_requests: 0, handover_records: 3 };
    fakeMediLab(...person({ sign_results: true, sign_reports: true, read_handover_records: true }));
    await renderShortcuts();

    expect(await screen.findByRole("button", { name: "Biên bản giao nhận, 3 đang chờ" })).toBeOnTheScreen();
    expect(screen.getByRole("button", { name: "Ký phiếu KQ, 120 đang chờ" })).toBeOnTheScreen();
    expect(screen.getByText("99+")).toBeOnTheScreen();
    expect(screen.getByRole("button", { name: "Ký kết quả" })).toBeOnTheScreen();
    expect(screen.getByRole("button", { name: "Lịch" })).toBeOnTheScreen();
  });
});
