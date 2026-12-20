import { fireEvent, screen } from "@testing-library/react-native";
import { router, useLocalSearchParams } from "expo-router";

import { result, sampleTest } from "../../testing/bench";
import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { SampleTestScreen } from "./SampleTestScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn(), replace: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

const API = "https://lab.example/medilab/api/v1";

describe("SampleTestScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(router.replace).mockClear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "4" });
  });

  it("shows the test and enters its result as a number with the decimals typed and its conclusion", async () => {
    const mediLab = fakeMediLab({ status: 200, body: sampleTest() }, { status: 200, body: result() });
    await renderSignedIn(<SampleTestScreen />);

    expect(await screen.findByRole("header", { name: "PTN.2026.0042" })).toBeOnTheScreen();
    expect(screen.getByText("QCVN 6-1:2010/BYT")).toBeOnTheScreen();
    await fireEvent.changeText(screen.getByLabelText("Giá trị (mg/L)"), "0,0080");
    await fireEvent.press(screen.getByRole("button", { name: "Lưu kết quả" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Chọn đánh giá theo quy chuẩn.");
    await fireEvent.press(screen.getByRole("radio", { name: "Đạt" }));
    await fireEvent.press(screen.getByRole("button", { name: "Lưu kết quả" }));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/sample-tests/4/results`,
      body: { value: 0.008, decimals: 4, kind: "measured", conclusion: "pass" },
    });
    expect(mediLab.sent[1].headers["Idempotency-Key"]).toBeTruthy();
    expect(router.replace).toHaveBeenCalledWith({ pathname: "/results/[id]", params: { id: "31" } });
  });

  it("suggests below the LOQ from the value and prints the LOQ, and refuses a value that is not a number", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: sampleTest({ comparison_requested: false, regulation: "" }) },
      { status: 200, body: result({ value: 0.001, kind: "below_loq", value_display: "< 0,003 mg/L" }) },
    );
    await renderSignedIn(<SampleTestScreen />);

    await fireEvent.changeText(await screen.findByLabelText("Giá trị (mg/L)"), "0.0x");
    await fireEvent.press(screen.getByRole("button", { name: "Lưu kết quả" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nhập một số, ví dụ 0,010.");
    expect(screen.queryByRole("radio", { name: "Đạt" })).toBeNull();
    await fireEvent.changeText(screen.getByLabelText("Giá trị (mg/L)"), "0,001");
    expect(screen.getByRole("radio", { name: "Dưới ngưỡng định lượng" })).toBeChecked();
    expect(screen.getByTestId("result-printed")).toHaveTextContent("In trên phiếu: < 0,003 mg/L");
    await fireEvent.press(screen.getByRole("button", { name: "Lưu kết quả" }));

    expect(mediLab.sent[1].body).toEqual({ value: 0.001, decimals: 3, kind: "below_loq" });
  });

  it("reports not detected without a value, printed without an LOD as KPH", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: sampleTest({ comparison_requested: false, regulation: "" }) },
      { status: 200, body: result({ value: null, kind: "not_detected", value_display: "KPH" }) },
    );
    await renderSignedIn(<SampleTestScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Lưu kết quả" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Nhập số đo, hoặc chọn dưới ngưỡng định lượng hay không phát hiện.",
    );
    await fireEvent.press(screen.getByRole("radio", { name: "Không phát hiện" }));
    expect(screen.getByTestId("result-printed")).toHaveTextContent("In trên phiếu: KPH");
    await fireEvent.press(screen.getByRole("button", { name: "Lưu kết quả" }));

    expect(mediLab.sent[1].body).toEqual({ value: null, kind: "not_detected" });
  });

  it("offers no below the LOQ when the way states no LOQ", async () => {
    fakeMediLab({ status: 200, body: sampleTest({ loq: null }) });
    await renderSignedIn(<SampleTestScreen />);
    await screen.findByLabelText("Giá trị (mg/L)");
    expect(screen.queryByRole("radio", { name: "Dưới ngưỡng định lượng" })).toBeNull();
  });

  it("enters a description for a descriptive way", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: sampleTest({ nature: "descriptive", comparison_requested: false, regulation: "" }) },
      { status: 200, body: result({ value: null, kind: "descriptive", value_text: "Không màu" }) },
    );
    await renderSignedIn(<SampleTestScreen />);

    expect(await screen.findByLabelText("Mô tả")).toBeOnTheScreen();
    expect(screen.queryByLabelText("Giá trị (mg/L)")).toBeNull();
    await fireEvent.press(screen.getByRole("button", { name: "Lưu kết quả" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nhập mô tả kết quả.");
    await fireEvent.changeText(screen.getByLabelText("Mô tả"), " Không màu ");
    await fireEvent.press(screen.getByRole("button", { name: "Lưu kết quả" }));

    expect(mediLab.sent[1].body).toEqual({ value_text: "Không màu" });
  });

  it("shows MediLab's refusal and keeps the entry", async () => {
    fakeMediLab(
      { status: 200, body: sampleTest() },
      refusal(409, "action_refused", "Chỉ nhập kết quả cho mẫu đã nhận."),
    );
    await renderSignedIn(<SampleTestScreen />);

    await fireEvent.changeText(await screen.findByLabelText("Giá trị (mg/L)"), "0.008");
    await fireEvent.press(screen.getByRole("radio", { name: "Đạt" }));
    await fireEvent.press(screen.getByRole("button", { name: "Lưu kết quả" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Chỉ nhập kết quả cho mẫu đã nhận.");
    expect(screen.getByLabelText("Giá trị (mg/L)")).toHaveDisplayValue("0.008");
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("opens the reported result instead of entering another", async () => {
    fakeMediLab({ status: 200, body: sampleTest({ can_enter_result: false, result: result() }) });
    await renderSignedIn(<SampleTestScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Mở kết quả" }));

    expect(screen.queryByRole("button", { name: "Lưu kết quả" })).toBeNull();
    expect(router.push).toHaveBeenCalledWith({ pathname: "/results/[id]", params: { id: "31" } });
  });

  it("shows the standards the test is done and compared under, with their warnings", async () => {
    fakeMediLab({
      status: 200,
      body: sampleTest({
        standards: {
          method_code: "SMEWW 3120:2023",
          method_name: "ICP-OES",
          has_steps: false,
          accreditation: "unlocked",
          accreditation_label: "Ngoài phạm vi công nhận, đã mở khóa",
          certificates: [],
          unlocked_by: "Nguyễn Thị Giang",
          unlock_reason: "Khách hàng đồng ý bằng văn bản.",
          regulation_code: "QCVN 6-1:2010/BYT",
          comparison: true,
          limit: "≤ 0.010 mg/L",
          lod: "0.005 mg/L",
          loq: "0.015 mg/L",
          warnings: ["LOQ (0.015 mg/L) cao hơn giới hạn (≤ 0.010 mg/L)."],
        },
      }),
    });
    await renderSignedIn(<SampleTestScreen />);

    expect(await screen.findByText("SMEWW 3120:2023 · ICP-OES")).toBeOnTheScreen();
    expect(
      screen.getByText("Ngoài phạm vi công nhận, đã mở khóa · Nguyễn Thị Giang: Khách hàng đồng ý bằng văn bản."),
    ).toBeOnTheScreen();
    expect(screen.getByText("≤ 0.010 mg/L")).toBeOnTheScreen();
    expect(screen.getByText("0.005 mg/L / 0.015 mg/L")).toBeOnTheScreen();
    expect(screen.getByText("Phương pháp này chưa có các bước.")).toBeOnTheScreen();
    expect(screen.getByTestId("test-standards-warnings")).toHaveTextContent(
      "LOQ (0.015 mg/L) cao hơn giới hạn (≤ 0.010 mg/L).",
    );
  });

  it("says the regulation sets no limit when the test is compared without one", async () => {
    fakeMediLab({
      status: 200,
      body: sampleTest({
        standards: {
          method_code: "SMEWW 3113B:2023",
          method_name: "SMEWW 3113B:2023",
          has_steps: true,
          accreditation: "accredited",
          accreditation_label: "Được công nhận",
          certificates: [{ id: 1, code: "VILAS 9001", valid_until: "2027-06-30" }],
          unlocked_by: "",
          unlock_reason: "",
          regulation_code: "QCVN 6-1:2010/BYT",
          comparison: true,
          limit: "",
          lod: "",
          loq: "",
          warnings: [],
        },
      }),
    });
    await renderSignedIn(<SampleTestScreen />);

    expect(await screen.findByText("SMEWW 3113B:2023")).toBeOnTheScreen();
    expect(screen.getByText("Được công nhận: VILAS 9001")).toBeOnTheScreen();
    expect(screen.getByText("Không có giới hạn cho loại mẫu này")).toBeOnTheScreen();
    expect(screen.queryByText("Phương pháp này chưa có các bước.")).toBeNull();
    expect(screen.queryByTestId("test-standards-warnings")).toBeNull();
  });
});
