import { fireEvent, screen } from "@testing-library/react-native";
import { router } from "expo-router";

import type { TestReportSummary } from "../../api";
import { fakeMediLab, kept } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { TestReportsScreen } from "./TestReportsScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn() },
  useFocusEffect: jest.fn(),
}));

const REPORT: TestReportSummary = {
  id: 12,
  code: "PKQ.2026.0004",
  title: "PKQ.2026.0004",
  request: "YC.26.11.0004",
  request_id: 8,
  customer: "Công ty Nước Uống Sạch",
  version: 1,
  language: "bilingual",
  language_label: "Song ngữ",
  status: "draft",
  status_label: "Nháp",
  issued_at: null,
};

describe("TestReportsScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(router.push).mockClear();
  });

  it("lists reports waiting for signature and opens the tapped report", async () => {
    const mediLab = fakeMediLab({ status: 200, body: { reports: [REPORT], next_after: null } });
    await renderSignedIn(<TestReportsScreen />);

    expect(await screen.findByText("PKQ.2026.0004")).toBeOnTheScreen();
    expect(screen.getByText("Công ty Nước Uống Sạch")).toBeOnTheScreen();
    expect(mediLab.sent[0].url).toBe("https://lab.example/medilab/api/v1/test-reports?awaiting=me");

    await fireEvent.press(screen.getByTestId("test-report-row"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/test-reports/[id]", params: { id: "12" } });
  });

  it("shows the empty message when no report waits for signature", async () => {
    fakeMediLab({ status: 200, body: { reports: [], next_after: null } });
    await renderSignedIn(<TestReportsScreen />);

    expect(await screen.findByText("Không có phiếu kết quả nào chờ bạn ký.")).toBeOnTheScreen();
  });
});
