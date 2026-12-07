import { fireEvent, screen } from "@testing-library/react-native";
import { useLocalSearchParams } from "expo-router";

import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { task } from "../../testing/home";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { LEAD, sample } from "../../testing/sample";
import { SampleScreen } from "./SampleScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

const API = "https://lab.example/medilab/api/v1";
const ZINC = task({ id: 22, name: "PTN.2026.0042: Zinc (Zn)", status: "open", assignee: "", action: "test" });
const CHEMISTRY_PORTION = { code: "PTN.2026.0042-1", department: { id: 3, name: "Hoá" }, tests: ["Lead (Pb)"], own: true };
const MICROBIOLOGY_PORTION = {
  code: "PTN.2026.0042-2",
  department: { id: 7, name: "Vi sinh" },
  tests: ["Coliforms"],
  own: false,
};

describe("SampleScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "42" });
  });

  it("shows a tester the sample without its customer and records its receipt by their department", async () => {
    const received = sample({
      handover: { department: "Hoá", received_at: "2026-11-13T03:00:00+00:00", received_by: "Nguyễn Văn An", can_receive: false },
    });
    const mediLab = fakeMediLab({ status: 200, body: sample() }, { status: 200, body: received });
    await renderSignedIn(<SampleScreen />);

    expect(await screen.findByRole("header", { name: "PTN.2026.0042" })).toBeOnTheScreen();
    expect(screen.getByText("Chai PET 500 mL")).toBeOnTheScreen();
    expect(screen.queryByText("Khách hàng")).toBeNull();
    expect(screen.getByText("Hoá chưa nhận mẫu.")).toBeOnTheScreen();

    await fireEvent.press(screen.getByRole("button", { name: "Ghi nhận đã nhận mẫu" }));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/samples/receive`,
      body: { code: "PTN.2026.0042" },
    });
    expect(await screen.findByText(/^Hoá đã nhận lúc .*, bởi Nguyễn Văn An\.$/)).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Ghi nhận đã nhận mẫu" })).toBeNull();
  });

  it("says why a sample not handed over to the person's department has no receipt for them", async () => {
    fakeMediLab({
      status: 200,
      body: sample({ handover: null, tasks: [], customer: "Công ty An Phú", customer_sample_name: "Nước khoáng" }),
    });
    await renderSignedIn(<SampleScreen />);

    expect(
      await screen.findByText(
        "Mẫu này không được bàn giao cho phòng ban của bạn, nên bạn không ghi nhận đã nhận mẫu.",
      ),
    ).toBeOnTheScreen();
    expect(screen.getByText("Công ty An Phú")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Ghi nhận đã nhận mẫu" })).toBeNull();
    expect(
      screen.getByText("Phòng ban của bạn không còn nhiệm vụ kiểm nghiệm nào chờ nhận trên mẫu này."),
    ).toBeOnTheScreen();
  });

  it("shows a person who does not test samples neither a handover nor testing tasks", async () => {
    fakeMediLab({
      status: 200,
      body: sample({ handover: null, tasks: [], tests_samples: false, customer: "Công ty An Phú" }),
    });
    await renderSignedIn(<SampleScreen />);

    expect(await screen.findByText("Công ty An Phú")).toBeOnTheScreen();
    expect(screen.queryByRole("header", { name: "Bàn giao cho phòng ban" })).toBeNull();
    expect(screen.queryByRole("header", { name: "Nhiệm vụ kiểm nghiệm chờ nhận" })).toBeNull();
  });

  it("claims the chosen testing tasks of the person's department", async () => {
    const mediLab = fakeMediLab(
      { status: 200, body: sample({ tasks: [LEAD, ZINC] }) },
      { status: 200, body: sample({ tasks: [ZINC] }) },
    );
    await renderSignedIn(<SampleScreen />);

    const claim = await screen.findByRole("button", { name: "Nhận các nhiệm vụ đã chọn (0)" });
    expect(claim).toBeDisabled();
    await fireEvent.press(screen.getByRole("checkbox", { name: /Lead \(Pb\)/ }));
    await fireEvent.press(screen.getByRole("button", { name: "Nhận các nhiệm vụ đã chọn (1)" }));

    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: `${API}/samples/42/claim`, body: { task_ids: [21] } });
    expect(await screen.findByText("Đã nhận 1 nhiệm vụ.")).toBeOnTheScreen();
    expect(screen.queryByRole("checkbox", { name: /Lead \(Pb\)/ })).toBeNull();
    expect(screen.getByRole("checkbox", { name: /Zinc \(Zn\)/ })).toBeOnTheScreen();
  });

  it("tells the person when someone else claimed a task first", async () => {
    fakeMediLab(
      { status: 200, body: sample() },
      refusal(409, "already_claimed", "PTN.2026.0042: Lead (Pb) đã có người nhận."),
    );
    await renderSignedIn(<SampleScreen />);

    await fireEvent.press(await screen.findByRole("checkbox", { name: /Lead \(Pb\)/ }));
    await fireEvent.press(screen.getByRole("button", { name: "Nhận các nhiệm vụ đã chọn (1)" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("PTN.2026.0042: Lead (Pb) đã có người nhận.");
  });

  it("lets a head of department ask for an insufficient sample on hold to be collected again", async () => {
    const onHold = sample({ status: "Tạm giữ", handover: null, tasks: [], can_collect_again: true });
    const mediLab = fakeMediLab(
      { status: 200, body: onHold },
      { status: 200, body: { ...onHold, can_collect_again: false } },
    );
    await renderSignedIn(<SampleScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Lấy lại mẫu" }));

    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: `${API}/samples/42/collect-again` });
    expect(await screen.findByText(/^Đã yêu cầu lấy lại mẫu PTN\.2026\.0042/)).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Lấy lại mẫu" })).toBeNull();
  });

  it("shows MediLab's refusal of a collection again", async () => {
    fakeMediLab(
      { status: 200, body: sample({ can_collect_again: true }) },
      refusal(409, "action_refused", "Chỉ trưởng phòng ban thử nghiệm PTN.2026.0042 mới yêu cầu lấy lại mẫu."),
    );
    await renderSignedIn(<SampleScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Lấy lại mẫu" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Chỉ trưởng phòng ban thử nghiệm PTN.2026.0042 mới yêu cầu lấy lại mẫu.",
    );
    expect(screen.queryByText(/^Đã yêu cầu lấy lại mẫu/)).toBeNull();
  });

  it("reads and receives a sample opened by its own department's portion label by that label", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "42", label: "PTN.2026.0042-1" });
    const received = sample({
      portion: CHEMISTRY_PORTION,
      handover: { department: "Hoá", received_at: "2026-11-13T03:00:00+00:00", received_by: "Nguyễn Văn An", can_receive: false },
    });
    const mediLab = fakeMediLab({ status: 200, body: sample({ portion: CHEMISTRY_PORTION }) }, { status: 200, body: received });
    await renderSignedIn(<SampleScreen />);

    expect(await screen.findByText("PTN.2026.0042-1 · Hoá")).toBeOnTheScreen();
    expect(mediLab.sent[0].url).toBe(`${API}/samples/lookup?code=PTN.2026.0042-1`);
    expect(screen.queryByText(/^Phần mẫu này thuộc/)).toBeNull();

    await fireEvent.press(screen.getByRole("button", { name: "Ghi nhận đã nhận mẫu" }));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/samples/receive`,
      body: { code: "PTN.2026.0042-1" },
    });
    expect(await screen.findByText(/^Hoá đã nhận lúc .*, bởi Nguyễn Văn An\.$/)).toBeOnTheScreen();
  });

  it("offers no receipt for another department's portion and says whose it is and how to record the receipt", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "42", label: "PTN.2026.0042-2" });
    fakeMediLab({
      status: 200,
      body: sample({
        portion: MICROBIOLOGY_PORTION,
        handover: { department: "Hoá", received_at: null, received_by: "", can_receive: false },
      }),
    });
    await renderSignedIn(<SampleScreen />);

    expect(await screen.findByText("PTN.2026.0042-2 · Vi sinh")).toBeOnTheScreen();
    expect(screen.getByText("Coliforms")).toBeOnTheScreen();
    expect(
      screen.getByText(
        "Phần mẫu này thuộc Vi sinh. Phòng ban của bạn ghi nhận đã nhận mẫu bằng tem của mẫu hoặc tem phần mẫu của mình.",
      ),
    ).toBeOnTheScreen();
    expect(screen.getByText("Hoá chưa nhận mẫu.")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Ghi nhận đã nhận mẫu" })).toBeNull();
  });

  it("only says whose portion it is once the person's department received the sample", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "42", label: "PTN.2026.0042-2" });
    const handover = { department: "Hoá", received_at: "2026-11-13T03:00:00+00:00", received_by: "Nguyễn Văn An", can_receive: false };
    fakeMediLab({ status: 200, body: sample({ portion: MICROBIOLOGY_PORTION, handover }) });
    await renderSignedIn(<SampleScreen />);

    expect(await screen.findByText("Phần mẫu này thuộc Vi sinh.")).toBeOnTheScreen();
    expect(screen.queryByText(/Phòng ban của bạn ghi nhận/)).toBeNull();
  });

  it("claims a task on a portion's label by that label and keeps showing the portion from the answer", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "42", label: "PTN.2026.0042-1" });
    const mediLab = fakeMediLab(
      { status: 200, body: sample({ portion: CHEMISTRY_PORTION }) },
      { status: 200, body: sample({ portion: CHEMISTRY_PORTION, tasks: [] }) },
    );
    await renderSignedIn(<SampleScreen />);

    await fireEvent.press(await screen.findByRole("checkbox", { name: /Lead \(Pb\)/ }));
    await fireEvent.press(screen.getByRole("button", { name: "Nhận các nhiệm vụ đã chọn (1)" }));

    expect(await screen.findByText("Đã nhận 1 nhiệm vụ.")).toBeOnTheScreen();
    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/samples/42/claim?code=PTN.2026.0042-1`,
      body: { task_ids: [21] },
    });
    expect(mediLab.sent).toHaveLength(2);
    expect(screen.getByText("PTN.2026.0042-1 · Hoá")).toBeOnTheScreen();
  });

  it("asks for a sample opened by a portion's label to be collected again by that label", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "42", label: "PTN.2026.0042-1" });
    const onHold = sample({ status: "Tạm giữ", portion: CHEMISTRY_PORTION, handover: null, tasks: [], can_collect_again: true });
    const mediLab = fakeMediLab(
      { status: 200, body: onHold },
      { status: 200, body: { ...onHold, can_collect_again: false } },
    );
    await renderSignedIn(<SampleScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Lấy lại mẫu" }));

    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: `${API}/samples/42/collect-again?code=PTN.2026.0042-1` });
    expect(await screen.findByText(/^Đã yêu cầu lấy lại mẫu PTN\.2026\.0042/)).toBeOnTheScreen();
    expect(mediLab.sent).toHaveLength(2);
    expect(screen.getByText("PTN.2026.0042-1 · Hoá")).toBeOnTheScreen();
  });

  it("says when the person can no longer see the sample", async () => {
    fakeMediLab(refusal(404, "not_found", "Không tìm thấy gì ở địa chỉ này."));
    await renderSignedIn(<SampleScreen />);

    expect(await screen.findByText("Bạn không còn xem được mẫu này.")).toBeOnTheScreen();
  });
});
