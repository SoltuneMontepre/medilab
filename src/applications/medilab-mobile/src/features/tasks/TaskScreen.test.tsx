import { fireEvent, screen } from "@testing-library/react-native";
import { router, useLocalSearchParams } from "expo-router";

import type { TaskDetail } from "../../api";
import { sampleTest } from "../../testing/bench";
import { fakeMediLab, kept, refusal } from "../../testing/fakeMediLab";
import { task } from "../../testing/home";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { TaskScreen } from "./TaskScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({
  router: { push: jest.fn() },
  useFocusEffect: jest.fn(),
  useLocalSearchParams: jest.fn(),
}));

const NO_ACTIONS = { claim: false, start: false, done: false, assign: false, arrive: false, fail: false };

function detail(values: Partial<TaskDetail> = {}): TaskDetail {
  return {
    ...task({ id: 11, name: "Lead (Pb)", status: "open", assignee: "" }),
    note: "",
    reassign_reason: "",
    cancel_reason: "",
    assigned_by: "",
    steps: [],
    samples: [],
    handover_record_id: null,
    handover_record_signed: false,
    actions: NO_ACTIONS,
    ...values,
  };
}

const QUEUED = detail({
  closed_by_system: true,
  action: "test",
  document: { model: "medilab.sample.test", id: 4, code: "MS-2026-0042", screen: "sample_test" },
  steps: [
    { minutes: 15, instruction: "Weigh the test portion.", note: "", location: "Balance room" },
    { minutes: 480, instruction: "Ash the test portion.", note: "Raise the temperature gradually.", location: "" },
  ],
  actions: { ...NO_ACTIONS, claim: true },
});
// The sample test the testing task opens, which takes no result while the task waits in the queue.
const TEST = { status: 200, body: sampleTest({ can_enter_result: false }) };

describe("TaskScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(router.push).mockClear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "11" });
  });

  it("shows a testing task with its test and its method's steps and claims it", async () => {
    const claimed = { ...QUEUED, status: "assigned" as const, assignee: "Nguyễn Văn An", actions: NO_ACTIONS };
    const mediLab = fakeMediLab({ status: 200, body: QUEUED }, TEST, { status: 200, body: claimed });
    await renderSignedIn(<TaskScreen />);

    expect(await screen.findByText("Bước 1 · 15 phút")).toBeOnTheScreen();
    expect(await screen.findByText("Chì (Pb) – TCVN 7602:2007")).toBeOnTheScreen();
    expect(screen.getAllByText("PTN.2026.0042")[0]).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Nhập kết quả" })).toBeNull();
    expect(screen.getByText("Ash the test portion.")).toBeOnTheScreen();
    expect(screen.getByText("Tại: Balance room")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Đánh dấu xong" })).toBeNull();

    await fireEvent.press(screen.getByRole("button", { name: "Nhận việc" }));

    expect(mediLab.sent[1].url).toBe("https://lab.example/medilab/api/v1/sample-tests/4");
    expect(mediLab.sent[2]).toMatchObject({ method: "POST", url: "https://lab.example/medilab/api/v1/tasks/11/claim" });
    expect(await screen.findByText("Nguyễn Văn An")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Nhận việc" })).toBeNull();
  });

  it("tells the second person to claim a task that it is already claimed", async () => {
    fakeMediLab({ status: 200, body: QUEUED }, TEST, refusal(409, "already_claimed", "Lead (Pb) đã có người nhận."));
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Nhận việc" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Lead (Pb) đã có người nhận.");
  });

  it("starts a task created by hand and marks it done", async () => {
    const mine = detail({ status: "assigned", actions: { ...NO_ACTIONS, start: true, done: true } });
    const started = { ...mine, status: "in_progress" as const, actions: { ...NO_ACTIONS, done: true } };
    const done = { ...mine, status: "done" as const, actions: NO_ACTIONS };
    const mediLab = fakeMediLab(
      { status: 200, body: mine },
      { status: 200, body: started },
      { status: 200, body: done },
    );
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Bắt đầu" }));
    expect(await screen.findByText("Đang làm")).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole("button", { name: "Đánh dấu xong" }));

    expect(await screen.findByText("Đã xong")).toBeOnTheScreen();
    expect(mediLab.sent.map((sent) => sent.url.split("/").pop())).toEqual(["11", "start", "done"]);
  });

  it("opens the task's document at its action, and assigns it with the permission", async () => {
    fakeMediLab({ status: 200, body: { ...QUEUED, actions: { ...NO_ACTIONS, assign: true } } }, TEST);
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Mở MS-2026-0042" }));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/sample-tests/[id]", params: { id: "4" } });
    await fireEvent.press(screen.getByRole("button", { name: "Giao việc" }));
    expect(router.push).toHaveBeenLastCalledWith({ pathname: "/tasks/[id]/assign", params: { id: "11" } });
  });

  it("opens the sample of a department receipt task, where the department records the receipt", async () => {
    const receipt = detail({
      name: "Phòng ban tiếp nhận mẫu: PTN.26.12.0013",
      closed_by_system: true,
      action: "receive",
      document: { model: "medilab.sample", id: 42, code: "PTN.26.12.0013", screen: "sample" },
      actions: { ...NO_ACTIONS, claim: true },
    });
    fakeMediLab({ status: 200, body: receipt });
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Mở PTN.26.12.0013" }));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/samples/[id]", params: { id: "42" } });
    expect(screen.getByRole("header", { name: "PTN.26.12.0013" })).toBeTruthy();
  });

  it("opens the report of a delivery task on its delivery screen", async () => {
    const posting = detail({
      name: "Gửi bưu điện phiếu kết quả PKQ.2026.0004",
      document: { model: "medilab.test.report", id: 12, code: "PKQ.2026.0004", screen: "report_delivery" },
    });
    fakeMediLab({ status: 200, body: posting });
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Mở PKQ.2026.0004" }));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/report-deliveries/[id]", params: { id: "12" } });
  });

  it("opens the dispatch of a carry task on its dispatch screen", async () => {
    const carry = detail({
      name: "Mang phiếu gửi thầu phụ GTP.2026.0003",
      document: { model: "medilab.subcontract.dispatch", id: 7, code: "GTP.2026.0003", screen: "subcontract_dispatch" },
    });
    fakeMediLab({ status: 200, body: carry });
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Mở GTP.2026.0003" }));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/subcontract-dispatches/[id]", params: { id: "7" } });
  });

  it("opens the result entry of the testing task the person works on", async () => {
    fakeMediLab(
      { status: 200, body: { ...QUEUED, status: "in_progress", actions: { ...NO_ACTIONS, done: false } } },
      { status: 200, body: sampleTest() },
    );
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Nhập kết quả" }));

    expect(router.push).toHaveBeenCalledWith({ pathname: "/sample-tests/[id]", params: { id: "4" } });
  });

  it("says when the person can no longer see the task", async () => {
    fakeMediLab(refusal(404, "not_found", "Không tìm thấy gì ở địa chỉ này."));
    await renderSignedIn(<TaskScreen />);

    expect(await screen.findByText("Bạn không còn xem được nhiệm vụ này, hoặc nhiệm vụ đã bị xoá.")).toBeOnTheScreen();
  });

  it("keeps the task as it was when an action cannot reach MediLab", async () => {
    const mediLab = fakeMediLab({ status: 200, body: QUEUED }, TEST, "unreachable");
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Nhận việc" }));

    expect(await screen.findByText(/Không kết nối được MediLab/)).toBeOnTheScreen();
    mediLab.plan({ status: 200, body: { ...QUEUED, actions: NO_ACTIONS } });
    await fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
    expect(mediLab.sent[3].url).toBe("https://lab.example/medilab/api/v1/tasks/11/claim");
  });

  it("shows a collection task with its time and place, opens its sample and offers no mark done", async () => {
    const collection = detail({
      name: "Lấy mẫu nước ao",
      status: "in_progress",
      planned_start: "2026-11-17T02:00:00Z",
      planned_end: "2026-11-17T03:00:00Z",
      location: "Ao số 2, trang trại Phạm Văn Long",
      document: { model: "medilab.sample", id: 42, code: "PTN.2026.0042", screen: "sample" },
      samples: [
        {
          id: 42,
          code: "PTN.2026.0042",
          sampling_location: "Ao số 2, trang trại Phạm Văn Long",
          status: "received",
          status_label: "Đã về đến đơn vị",
          recorded: false,
          missing_count: 0,
        },
      ],
    });
    fakeMediLab({ status: 200, body: collection });
    await renderSignedIn(<TaskScreen />);

    expect((await screen.findAllByText("Ao số 2, trang trại Phạm Văn Long"))[0]).toBeOnTheScreen();
    expect(screen.getByText("Mẫu cần lấy")).toBeOnTheScreen();
    expect(screen.getAllByRole("button", { name: "Mở PTN.2026.0042" })).toHaveLength(1);
    expect(screen.queryByTestId("task-done")).toBeNull();

    await fireEvent.press(screen.getByTestId("collection-sample-42"));
    expect(router.push).toHaveBeenCalledWith({ pathname: "/samples/[id]", params: { id: "42" } });
  });

  it("records a failed collection with its reason and shows the cancelled task", async () => {
    const sample = { id: 42, code: "PTN.2026.0042", sampling_location: "", recorded: false, missing_count: 0 };
    const started = detail({
      status: "in_progress",
      handover_record_id: 12,
      samples: [{ ...sample, status: "collecting", status_label: "Đang đi lấy mẫu tại khách hàng" }],
      actions: { ...NO_ACTIONS, arrive: true, fail: true },
    });
    const cancelled = {
      ...started,
      status: "cancelled" as const,
      cancel_reason: "Không có ai ở nơi lấy mẫu",
      handover_record_id: null,
      samples: [{ ...sample, status: "expected", status_label: "Đang chờ mẫu" }],
      actions: NO_ACTIONS,
    };
    const mediLab = fakeMediLab({ status: 200, body: started }, { status: 200, body: cancelled });
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByTestId("task-fail"));
    expect(screen.getByTestId("fail-confirm")).toBeDisabled();
    await fireEvent.changeText(screen.getByTestId("fail-reason"), "  Không có ai ở nơi lấy mẫu ");
    await fireEvent.press(screen.getByTestId("fail-confirm"));

    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: "https://lab.example/medilab/api/v1/tasks/11/collection-failed",
    });
    expect(mediLab.sent[1].body).toEqual({ reason: "Không có ai ở nơi lấy mẫu" });
    expect(await screen.findByText("Không có ai ở nơi lấy mẫu")).toBeOnTheScreen();
    expect(screen.getByText("Lý do không lấy được mẫu")).toBeOnTheScreen();
    expect(screen.queryByTestId("task-fail")).toBeNull();
    expect(screen.queryByTestId("task-handover-record")).toBeNull();
  });

  it("keeps opening the signed record of the trip and records nothing more on it", async () => {
    const signed = detail({
      status: "in_progress",
      handover_record_id: 12,
      handover_record_signed: true,
      samples: [
        {
          id: 42,
          code: "PTN.2026.0042",
          sampling_location: "",
          status: "collecting",
          status_label: "Đang đi lấy mẫu tại khách hàng",
          recorded: true,
          missing_count: 0,
        },
      ],
      actions: { ...NO_ACTIONS, arrive: true },
    });
    fakeMediLab({ status: 200, body: signed });
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByTestId("task-handover-record"));
    expect(router.push).toHaveBeenLastCalledWith({ pathname: "/handover-records/[id]", params: { id: "12" } });
    expect(screen.queryByRole("button", { name: "Ghi nhận PTN.2026.0042 tại nơi lấy mẫu" })).toBeNull();
    expect(screen.queryByTestId("task-fail")).toBeNull();
    expect(screen.queryByTestId("task-done")).toBeNull();
  });

  it("starts a collection, records its samples at the site, opens its record and confirms their arrival", async () => {
    const sample = { id: 42, code: "PTN.2026.0042", sampling_location: "", recorded: false, missing_count: 0 };
    const assigned = detail({
      name: "Lấy mẫu nước khoáng",
      status: "assigned",
      document: { model: "medilab.test.request", id: 7, code: "YC.2026.0007", screen: "test_request" },
      samples: [{ ...sample, status: "expected", status_label: "Đang chờ mẫu" }],
      actions: { ...NO_ACTIONS, start: true },
    });
    const started = {
      ...assigned,
      status: "in_progress" as const,
      handover_record_id: 12,
      samples: [{ ...sample, status: "collecting", status_label: "Đang đi lấy mẫu tại khách hàng", recorded: true }],
      actions: { ...NO_ACTIONS, arrive: true },
    };
    const arrived = {
      ...started,
      status: "done" as const,
      handover_record_signed: true,
      samples: [{ ...sample, status: "received", status_label: "Đã về đến đơn vị", recorded: true }],
      actions: NO_ACTIONS,
    };
    const mediLab = fakeMediLab(
      { status: 200, body: assigned },
      { status: 200, body: started },
      { status: 200, body: arrived },
    );
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Bắt đầu đi lấy mẫu" }));
    expect(await screen.findByText("Đang đi lấy mẫu tại khách hàng · Đã ghi nhận tại nơi lấy mẫu")).toBeOnTheScreen();

    await fireEvent.press(screen.getByRole("button", { name: "Ghi nhận PTN.2026.0042 tại nơi lấy mẫu" }));
    expect(router.push).toHaveBeenLastCalledWith({
      pathname: "/handover-records/[id]/samples/[sampleId]",
      params: { id: "12", sampleId: "42", code: "PTN.2026.0042" },
    });
    await fireEvent.press(screen.getByTestId("task-handover-record"));
    expect(router.push).toHaveBeenLastCalledWith({ pathname: "/handover-records/[id]", params: { id: "12" } });

    await fireEvent.press(screen.getByTestId("task-arrive"));
    await fireEvent.changeText(screen.getByTestId("arrival-storage"), "Tủ lạnh 2");
    await fireEvent.press(screen.getByTestId("arrival-confirm"));

    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: "https://lab.example/medilab/api/v1/tasks/11/start" });
    expect(mediLab.sent[2]).toMatchObject({
      method: "POST",
      url: "https://lab.example/medilab/api/v1/tasks/11/samples-arrived",
    });
    expect(mediLab.sent[2].body).toEqual({ storage_location: "Tủ lạnh 2" });
    expect(await screen.findByText("Đã về đến đơn vị · Đã ghi nhận tại nơi lấy mẫu")).toBeOnTheScreen();
    expect(screen.queryByTestId("task-arrive")).toBeNull();
    // The arrival ended the trip, which still opens its signed record.
    expect(screen.getByText("Đã xong")).toBeOnTheScreen();
    await fireEvent.press(screen.getByTestId("task-handover-record"));
    expect(router.push).toHaveBeenLastCalledWith({ pathname: "/handover-records/[id]", params: { id: "12" } });
  });

  it("records the rest of a received sample handed over short at the site", async () => {
    const started = detail({
      status: "in_progress",
      handover_record_id: 12,
      document: { model: "medilab.test.request", id: 7, code: "YC.2026.0007", screen: "test_request" },
      samples: [
        {
          id: 42,
          code: "PTN.2026.0042",
          sampling_location: "",
          status: "received",
          status_label: "Đã về đến đơn vị",
          recorded: false,
          missing_count: 1,
        },
      ],
    });
    fakeMediLab({ status: 200, body: started });
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByRole("button", { name: "Ghi nhận PTN.2026.0042 tại nơi lấy mẫu" }));

    expect(router.push).toHaveBeenLastCalledWith({
      pathname: "/handover-records/[id]/samples/[sampleId]",
      params: { id: "12", sampleId: "42", code: "PTN.2026.0042" },
    });
  });

  it("says why the arrival is refused while the handover record is unsigned", async () => {
    const started = detail({
      status: "in_progress",
      handover_record_id: 12,
      samples: [
        {
          id: 42,
          code: "PTN.2026.0042",
          sampling_location: "",
          status: "collecting",
          status_label: "",
          recorded: true,
          missing_count: 0,
        },
      ],
      actions: { ...NO_ACTIONS, arrive: true },
    });
    fakeMediLab(
      { status: 200, body: started },
      refusal(409, "action_refused", "Hãy cho khách hàng ký biên bản giao nhận mẫu trước khi xác nhận mẫu đã về."),
    );
    await renderSignedIn(<TaskScreen />);

    await fireEvent.press(await screen.findByTestId("task-arrive"));
    await fireEvent.press(screen.getByTestId("arrival-confirm"));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Hãy cho khách hàng ký biên bản/);
  });
});
