import { fireEvent, screen } from "@testing-library/react-native";
import { router, useLocalSearchParams } from "expo-router";

import type { TestRequest } from "../../api";
import { fakeMediLab, kept } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { TestRequestScreen } from "./TestRequestScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn(), replace: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

function sampleRequest(overrides: Partial<TestRequest> = {}): TestRequest {
  return {
    id: 8,
    code: "YC.26.11.0004",
    status: "completed",
    status_label: "Hoàn thành",
    request_date: "2026-11-25",
    committed_date: "2026-11-30",
    priority: true,
    note: "Bảo quản lạnh 4 °C.",
    customer: "Công ty Nước Uống Sạch",
    samples: [
      {
        id: 19,
        code: "PTN.26.11.0001",
        sample_type: "Nước uống đóng chai",
        customer_sample_name: "Nước khoáng lô 1001",
        status: "Hoàn thành",
        tests: [{ id: 91, code: "PTN.26.11.0001", parameter: "Chì (Pb)", status: "Đã duyệt" }],
      },
    ],
    reports: [
      {
        id: 12,
        code: "PKQ.2026.0004",
        title: "PKQ.2026.0004",
        version: 1,
        status: "draft",
        status_label: "Nháp",
      },
    ],
    ...overrides,
  };
}

describe("TestRequestScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(router.push).mockClear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "8" });
  });

  it("shows the request read-only with its customer, samples, tests, reports and chatter", async () => {
    fakeMediLab({ status: 200, body: sampleRequest() });
    await renderSignedIn(<TestRequestScreen />);

    expect(await screen.findByText("2026-11-30")).toBeOnTheScreen();
    expect(screen.getAllByText("Công ty Nước Uống Sạch").length).toBeGreaterThan(0);
    expect(screen.getByTestId("test-request-read-only")).toBeOnTheScreen();

    await fireEvent.press(screen.getByTestId("request-sample-19"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/samples/[id]", params: { id: "19" } });

    await fireEvent.press(screen.getByTestId("request-test-91"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/sample-tests/[id]", params: { id: "91" } });

    await fireEvent.press(screen.getByTestId("request-report-12"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/test-reports/[id]", params: { id: "12" } });

    await fireEvent.press(screen.getByTestId("open-chatter"));
    expect(router.push).toHaveBeenCalledWith({
      pathname: "/chatter/[model]/[id]",
      params: { model: "medilab.test.request", id: "8", code: "YC.26.11.0004" },
    });
  });

  it("leaves out the customer and customer sample name when null", async () => {
    fakeMediLab({
      status: 200,
      body: sampleRequest({
        customer: null,
        samples: [
          {
            id: 19,
            code: "PTN.26.11.0001",
            sample_type: "Nước uống đóng chai",
            customer_sample_name: null,
            status: "Đang thử",
            tests: [],
          },
        ],
      }),
    });
    await renderSignedIn(<TestRequestScreen />);

    expect(await screen.findByText("PTN.26.11.0001")).toBeOnTheScreen();
    expect(screen.queryByText("Khách hàng")).toBeNull();
    expect(screen.queryByText("Công ty Nước Uống Sạch")).toBeNull();
  });
});
