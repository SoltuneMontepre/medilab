import { fireEvent, screen } from "@testing-library/react-native";
import { router } from "expo-router";

import type { ChangeRequestSummary } from "../../api";
import { fakeMediLab, kept } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { ChangeRequestsScreen } from "./ChangeRequestsScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn() },
  useFocusEffect: jest.fn(),
}));

const ITEM: ChangeRequestSummary = {
  id: 21,
  code: "YCTD.2026.0001",
  document_name: "PTN.26.11.0001 – pH (v1)",
  requested_change: "Đổi giá trị pH từ 7,2 sang 7,4.",
  requested_by: "Nguyễn Văn An",
  requested_at: "2026-11-29T08:30:00+00:00",
  status: "requested",
  status_label: "Chờ duyệt",
};

describe("ChangeRequestsScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(router.push).mockClear();
  });

  it("lists change requests waiting for approval and opens the chosen one", async () => {
    fakeMediLab({ status: 200, body: { change_requests: [ITEM], next_after: null } });
    await renderSignedIn(<ChangeRequestsScreen />);

    expect(await screen.findByText("YCTD.2026.0001")).toBeOnTheScreen();
    expect(screen.getByText("Đổi giá trị pH từ 7,2 sang 7,4.")).toBeOnTheScreen();

    await fireEvent.press(screen.getByTestId("change-request-row"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/change-requests/[id]", params: { id: "21" } });
  });
});
