import { act, fireEvent, screen, within } from "@testing-library/react-native";
import { router, useLocalSearchParams } from "expo-router";

import type { AssistantEvent, AssistantSign, AssistantSummaryLine } from "../../api";
import {
  AT,
  DONE,
  FIRST_TASK,
  LIMIT_MESSAGE,
  REFUSED,
  SECOND_TASK,
  action,
  limit,
  planCard,
  planLine,
  refusedPlan,
  refusedPlanSteps,
  wentOn,
} from "../../testing/assistant";
import { fakeMediLab, kept } from "../../testing/fakeMediLab";
import { renderSignedIn } from "../../testing/renderSignedIn";
import { documentPath } from "../documents/documentPath";
import { AssistantScreen } from "./AssistantScreen";
import { period } from "./ChangeSummary";
import { readableDate } from "./text";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
// The screen's focus effect, run again as when the person comes back to the screen.
const mockFocus: { effect?: () => void } = {};
jest.mock("expo-router", () => ({
  router: { back: jest.fn(), push: jest.fn() },
  useLocalSearchParams: jest.fn(),
  useFocusEffect: (effect: () => void) => {
    mockFocus.effect = effect;
  },
}));

const API = "https://lab.example/medilab/api/v1";

// A test report Võ Văn Tài signs himself, as `events.sign` gives it.
function sign(values: Partial<AssistantSign> = {}): AssistantEvent {
  return {
    type: "sign",
    action_id: 61,
    model: "medilab.test.report",
    id: 12,
    title: "Ký phiếu kết quả PKQ-0012",
    blocked: null,
    needs: [],
    state: "signing",
    ...values,
  };
}

// A conversation of Võ Văn Tài, read from its events.
function detail(events: AssistantEvent[]) {
  return {
    status: 200,
    body: { id: 5, title: "Nhận việc lấy mẫu", mode: "ask_first", last_used_at: AT, events },
  };
}

function asked(text: string): AssistantEvent[] {
  return [
    { type: "person", id: 1, text, images: [], records: [], at: AT, action: false },
    { type: "reply", id: "reply-1", at: AT },
  ];
}

async function open(events: AssistantEvent[], ...answers: Parameters<typeof fakeMediLab>) {
  const mediLab = fakeMediLab(detail(events), ...answers);
  await renderSignedIn(<AssistantScreen />);
  expect(await screen.findByTestId("assistant-text")).toBeOnTheScreen();
  return mediLab;
}

describe("AssistantScreen", () => {
  beforeEach(() => {
    kept().clear();
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "5" });
  });

  it("lists the changes of a plan's card, then each one refused or not attempted after Do it", async () => {
    const mediLab = await open([...asked("Nhận hai việc lấy mẫu"), { type: "action", action: planCard() }, DONE], {
      status: 200,
      body: { events: [...refusedPlanSteps(), { type: "action", action: refusedPlan() }, ...wentOn(41), DONE] },
    });

    expect(screen.getByText("Thực hiện 2 thay đổi")).toBeOnTheScreen();
    expect(screen.getAllByLabelText("Nhận công việc, Đang chờ")).toHaveLength(2);
    // Each change names its task, so the two claims are told apart.
    expect(within(screen.getByTestId("plan-line-0")).getByText("TASK-0007")).toBeOnTheScreen();
    expect(within(screen.getByTestId("plan-line-1")).getByText("TASK-0008")).toBeOnTheScreen();
    expect(screen.getAllByText("Võ Văn Tài")).toHaveLength(2);

    await fireEvent.press(screen.getByTestId("action-41-do"));

    expect(await screen.findByText(REFUSED)).toBeOnTheScreen();
    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: `${API}/assistant/actions/41/do` });
    expect(screen.getByLabelText("Nhận công việc, Thất bại")).toBeOnTheScreen();
    expect(screen.getByLabelText("Nhận công việc, Chưa thực hiện")).toBeOnTheScreen();
    expect(screen.queryByLabelText(/Hoàn thành$/)).not.toBeOnTheScreen();
    expect(screen.getByText("Bị từ chối")).toBeOnTheScreen();
    // The person's message that goes on after Do it, and its reply, which shows nothing, are not drawn.
    expect(screen.queryByTestId("person-90")).not.toBeOnTheScreen();
    expect(screen.queryByTestId("reply-reply-90")).not.toBeOnTheScreen();
  });

  it("offers the starters in a new conversation and sends the one tapped", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "new" });
    const mediLab = fakeMediLab(
      { status: 200, body: { conversations: [] } },
      { status: 200, body: { starters: [{ id: 3, text: "What are my tasks today?" }] } },
    );
    await renderSignedIn(<AssistantScreen />);

    await fireEvent.press(await screen.findByTestId("starter-3"));

    expect(mediLab.sent[1]).toMatchObject({ method: "GET", url: `${API}/assistant/starters` });
    expect(mediLab.sent[2]).toMatchObject({ method: "POST", url: `${API}/assistant/conversations` });
  });

  it("leaves out an unticked change of a plan's card, with every change that depends on it", async () => {
    const [first, second] = planCard().actions ?? [];
    const card = planCard({ actions: [first, { ...second, after: [0] }, planLine({ id: 43 })] });
    const mediLab = await open([...asked("Nhận ba việc lấy mẫu"), { type: "action", action: card }, DONE], {
      status: 200,
      body: { events: [{ type: "action", action: card }, DONE] },
    });

    await fireEvent.press(screen.getByTestId("plan-line-0-choose"));
    expect(screen.getByTestId("plan-line-0-choose")).not.toBeChecked();
    expect(screen.getByTestId("plan-line-1-choose")).not.toBeChecked();
    expect(screen.getByTestId("plan-line-2-choose")).toBeChecked();

    await fireEvent.press(screen.getByTestId("plan-line-1-choose"));
    expect(screen.getByTestId("plan-line-0-choose")).toBeChecked();

    await fireEvent.press(screen.getByTestId("plan-line-0-choose"));
    await fireEvent.press(screen.getByTestId("plan-line-2-choose"));
    expect(screen.getByTestId("action-41-do")).toBeDisabled();

    await fireEvent.press(screen.getByTestId("plan-line-2-choose"));
    await fireEvent.press(screen.getByTestId("action-41-do"));
    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/assistant/actions/41/do`,
      body: { chosen: [43] },
    });
  });

  it("shows the reply that goes on after Do it under the card made, without an empty bubble", async () => {
    const made = planCard({
      state: "done",
      confirmation: "Đã nhận TASK-0007 và TASK-0008.",
      actions: (planCard().actions ?? []).map((line) => ({ ...line, state: "done" as const })),
    });
    await open([...asked("Nhận hai việc lấy mẫu"), { type: "action", action: planCard() }, DONE], {
      status: 200,
      body: {
        events: [
          { type: "action", action: made },
          ...wentOn(41),
          { type: "text", text: "Cả hai việc đã là của bạn." },
          DONE,
        ],
      },
    });

    await fireEvent.press(screen.getByTestId("action-41-do"));

    expect(await screen.findByText("Cả hai việc đã là của bạn.")).toBeOnTheScreen();
    expect(screen.getByText("Đã thực hiện 2 thay đổi")).toBeOnTheScreen();
    expect(screen.getAllByLabelText("Đã nhận công việc, Hoàn thành")).toHaveLength(2);
    expect(screen.queryByTestId("person-90")).not.toBeOnTheScreen();
  });

  it("shows the limit a message is refused at, and keeps the message in the box", async () => {
    const mediLab = await open([], { status: 200, body: { events: [limit(), DONE] } });

    await fireEvent.changeText(screen.getByTestId("assistant-text"), "Nhận hai việc lấy mẫu");
    await fireEvent.press(screen.getByTestId("assistant-send"));

    expect(await screen.findByText(LIMIT_MESSAGE)).toBeOnTheScreen();
    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: `${API}/assistant/conversations/5/messages` });
    expect(screen.queryByText("Nhận hai việc lấy mẫu", { exact: true })).not.toBeOnTheScreen();
    expect(screen.getByTestId("assistant-text").props.value).toBe("Nhận hai việc lấy mẫu");
  });

  it("shows where something is done and what keeps the person from doing it now", async () => {
    await open([
      ...asked("Huỷ việc TASK-0007 ở đâu?"),
      { type: "step", id: "call-1", label: "Tìm chỗ làm", done_label: "Đã tìm chỗ làm", state: "done" },
      {
        type: "guide",
        id: "call-1",
        guide: {
          subject: "Huỷ công việc",
          record: FIRST_TASK,
          instead: "",
          steps: [{ label: "Mở công việc" }, { label: "Bấm Huỷ" }],
          reachable: false,
          reason: "not_now",
        },
      },
      DONE,
    ]);

    expect(screen.getByText("Huỷ công việc")).toBeOnTheScreen();
    expect(screen.getByText("Bấm Huỷ")).toBeOnTheScreen();
    expect(screen.getByTestId("chip-medilab.task-7")).toBeOnTheScreen();
    expect(screen.getByText("Mục này không hiển thị ở trạng thái hiện tại của bản ghi.")).toBeOnTheScreen();
  });

  it("answers a question of several records with each one ticked", async () => {
    const mediLab = await open(
      [
        ...asked("Nhận việc lấy mẫu nước"),
        {
          type: "question",
          id: "resolve",
          kind: "records",
          text: "Bạn muốn nhận việc nào?",
          records: [FIRST_TASK, SECOND_TASK],
          options: [],
          value: "",
          placeholder: "",
          multiple: true,
          chosen: [{ model: "medilab.task", id: 7 }],
        },
        DONE,
      ],
      {
        status: 200,
        body: {
          events: [{ type: "title", title: "Nhận việc lấy mẫu" }, { type: "text", text: "Mình đã chuẩn bị." }, DONE],
        },
      },
    );
    const first = screen.getByTestId("answer-medilab.task-7");
    const second = screen.getByTestId("answer-medilab.task-8");
    expect(first).toBeChecked();
    expect(second).not.toBeChecked();

    await fireEvent.press(second);
    expect(screen.getByTestId("answer-medilab.task-8")).toBeChecked();
    await fireEvent.press(screen.getByTestId("answer-use"));

    expect(await screen.findByText("Mình đã chuẩn bị.")).toBeOnTheScreen();
    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/assistant/conversations/5/messages`,
      body: {
        text: "Lấy mẫu nước Công ty An Phú, Lấy mẫu nước Công ty Bình Minh",
        references: [
          { model: "medilab.task", id: 7 },
          { model: "medilab.task", id: 8 },
        ],
      },
    });
  });

  it("draws a change's values, a document's lines and a schedule's moves", async () => {
    const lines: AssistantSummaryLine[] = Array.from({ length: 12 }, (_, index) => ({
      state: "added",
      label: `Chỉ tiêu ${index + 1}`,
      changes: [{ field: "Số lượng", before: "", after: "1" }],
    }));
    lines[0] = { state: "removed", label: "Chì (Pb)", changes: [] };
    lines[1] = { state: "changed", label: "Cadimi (Cd)", changes: [{ field: "Số lượng", before: "1", after: "2" }] };
    const slot = (start: string, end: string) => ({
      start: `2026-12-08T${start}+07:00`,
      end: `2026-12-08T${end}+07:00`,
    });
    await open([
      ...asked("Sửa việc, đơn và lịch"),
      { type: "action", action: action() },
      {
        type: "action",
        action: action({
          id: 52,
          label: "Sửa đơn hàng",
          summary: {
            kind: "fields",
            document: { model: "sale.order", id: 37, name: "S00037" },
            changes: [],
            lines,
          },
        }),
      },
      {
        type: "action",
        action: action({
          id: 53,
          label: "Duyệt điều chỉnh kế hoạch",
          summary: {
            kind: "schedule",
            document: { model: "medilab.plan.revision", id: 3, name: "Điều chỉnh 3" },
            changes: [{ field: "Số lần dời", before: "", after: "12" }],
            moves: [
              {
                record: { model: "medilab.machine.booking", id: 94, name: "PTN.26.12.0111: Malathion" },
                machine: "Máy sắc ký khí 3",
                from: slot("08:00", "12:00"),
                to: slot("12:00", "16:00"),
                state: "safe",
              },
              {
                record: { model: "medilab.machine.booking", id: 95, name: "PTN.26.12.0112: Chì" },
                machine: "Máy ICP-MS",
                from: null,
                to: slot("13:00", "15:00"),
                state: "at_risk",
              },
            ],
            moves_count: 12,
            counts: { shifted: 12 },
          },
        }),
      },
      DONE,
    ]);

    // Values before, struck through, and after, in the person's language.
    expect(screen.getByText(readableDate("2026-12-10 09:00", "vi"))).toHaveStyle({
      textDecorationLine: "line-through",
    });
    expect(screen.getByText(readableDate("2026-12-11 09:00", "vi"))).toBeOnTheScreen();
    // A document's lines: added, changed and removed, the first ten and how many more.
    expect(screen.getByLabelText("Bỏ đi: Chì (Pb)")).toBeOnTheScreen();
    expect(screen.getByLabelText("Thay đổi: Cadimi (Cd)")).toBeOnTheScreen();
    expect(screen.getByLabelText("Thêm mới: Chỉ tiêu 10")).toBeOnTheScreen();
    expect(screen.queryByLabelText("Thêm mới: Chỉ tiêu 11")).not.toBeOnTheScreen();
    expect(screen.getByText("và 2 mục khác")).toBeOnTheScreen();
    // A schedule's moves: each booking's slot before and after, and whether the move is safe.
    expect(screen.getByText("PTN.26.12.0111: Malathion")).toBeOnTheScreen();
    expect(screen.getByText("Máy sắc ký khí 3")).toBeOnTheScreen();
    expect(screen.getByText(period(slot("08:00", "12:00"), "vi"))).toHaveStyle({ textDecorationLine: "line-through" });
    expect(screen.getByText(period(slot("12:00", "16:00"), "vi"))).toBeOnTheScreen();
    expect(screen.getByText("Kịp hạn")).toBeOnTheScreen();
    expect(screen.getByText("Có nguy cơ trễ")).toBeOnTheScreen();
    expect(screen.getByText("và 10 mục khác")).toBeOnTheScreen();
  });

  it("makes a change only once its warnings are ticked, and sends the ticked ones with Do it", async () => {
    const late = "Hạn chót mới đã qua.";
    const mediLab = await open(
      [
        ...asked("Dời hạn chót TASK-0007"),
        {
          type: "action",
          action: action({
            summary: {
              kind: "fields",
              document: { model: "medilab.task", id: 7, name: "TASK-0007" },
              changes: [{ field: "Hạn chót", before: "2026-12-10 09:00", after: "2026-12-09 09:00" }],
              warnings: [
                { text: late, acknowledge: true },
                { text: "Người thực hiện sẽ được báo.", acknowledge: false },
              ],
            },
          }),
        },
        DONE,
      ],
      { status: 200, body: { events: [{ type: "action", action: action({ state: "done" }) }, DONE] } },
    );

    expect(screen.getByText("Người thực hiện sẽ được báo.")).toBeOnTheScreen();
    expect(screen.getByTestId("action-51-do")).toBeDisabled();

    await fireEvent.press(screen.getByLabelText(late));
    expect(screen.getByTestId("action-51-warning-0")).toBeChecked();
    expect(screen.getByTestId("action-51-do")).toBeEnabled();
    await fireEvent.press(screen.getByTestId("action-51-do"));

    expect(await screen.findByText("Đã sửa công việc")).toBeOnTheScreen();
    expect(mediLab.sent[1]).toMatchObject({
      method: "POST",
      url: `${API}/assistant/actions/51/do`,
      body: { acknowledged: [0] },
    });
  });

  it("opens the signing screen of a document to sign, and shows it signed once the person is back", async () => {
    const mediLab = await open([...asked("Ký giúp tôi phiếu PKQ-0012"), sign(), DONE], {
      status: 200,
      body: action({ id: 61, state: "done" }),
    });

    expect(screen.getByText("Ký phiếu kết quả PKQ-0012")).toBeOnTheScreen();
    await fireEvent.press(screen.getByTestId("sign-61-open"));
    expect(router.push).toHaveBeenCalledWith(documentPath({ model: "medilab.test.report", id: 12 }));

    await act(async () => mockFocus.effect?.());

    expect(await screen.findByText("Đã ký")).toBeOnTheScreen();
    expect(mediLab.sent[1]).toMatchObject({ method: "POST", url: `${API}/assistant/actions/61/signed` });
    expect(screen.queryByTestId("sign-61-open")).not.toBeOnTheScreen();
    // Coming back again reports nothing more.
    await act(async () => mockFocus.effect?.());
    expect(mediLab.sent).toHaveLength(2);
  });

  it("shows a signing left unsigned, and what to set up before a signature that is refused", async () => {
    await open([
      ...asked("Ký các phiếu"),
      sign({ state: "cancelled" }),
      sign({
        action_id: 62,
        id: 13,
        title: "Ký phiếu kết quả PKQ-0013",
        blocked: "Bạn chưa thể ký phiếu này.",
        needs: ["Tải lên ảnh chữ ký"],
      }),
      DONE,
    ]);

    expect(screen.getByText("Chưa ký")).toBeOnTheScreen();
    expect(screen.getByText("Bạn chưa thể ký phiếu này.")).toBeOnTheScreen();
    expect(screen.getByText("• Tải lên ảnh chữ ký")).toBeOnTheScreen();
    expect(screen.queryByTestId("sign-62-open")).not.toBeOnTheScreen();

    await fireEvent.press(screen.getByTestId("sign-62-my-signature"));
    expect(router.push).toHaveBeenCalledWith("/my-signature");
  });

  it("tags a record found after typing @, and sends it with the message", async () => {
    const mediLab = await open(
      [],
      { status: 200, body: { records: [FIRST_TASK, SECOND_TASK] } },
      { status: 200, body: { events: [{ type: "text", text: "TASK-0007 đang mở." }, DONE] } },
    );
    const box = screen.getByTestId("assistant-text");

    await fireEvent.changeText(box, "Xem @");
    expect(screen.getByText("Nhập mã hoặc tên")).toBeOnTheScreen();
    await fireEvent.changeText(box, "Xem @TASK");
    expect(screen.getByText("Đang tìm…")).toBeOnTheScreen();

    await fireEvent.press(await screen.findByTestId("assistant-found-medilab.task-7"));

    expect(mediLab.sent[1]).toMatchObject({ method: "GET", url: `${API}/assistant/records?q=TASK` });
    expect(screen.getByTestId("assistant-text").props.value).toBe("Xem ");
    expect(screen.queryByTestId("assistant-found")).not.toBeOnTheScreen();
    expect(screen.getByLabelText("Bỏ đính kèm TASK-0007")).toBeOnTheScreen();

    await fireEvent.press(screen.getByTestId("assistant-send"));

    expect(await screen.findByText("TASK-0007 đang mở.")).toBeOnTheScreen();
    expect(mediLab.sent[2]).toMatchObject({
      method: "POST",
      url: `${API}/assistant/conversations/5/messages`,
      body: { text: "Xem", references: [{ model: "medilab.task", id: 7 }] },
    });
    expect(screen.queryByTestId("assistant-tag-medilab.task-7")).not.toBeOnTheScreen();
  });

  it("says when no record is found, and keeps the document the screen was opened from as the first tag", async () => {
    jest.mocked(useLocalSearchParams).mockReturnValue({ id: "5", model: "medilab.test.report", record: "12", name: "PKQ-0012" });
    await open([], { status: 200, body: { records: [] } });

    expect(screen.getByTestId("assistant-tag-medilab.test.report-12")).toBeOnTheScreen();
    await fireEvent.changeText(screen.getByTestId("assistant-text"), "@ZZZ");

    expect(await screen.findByText("Không tìm thấy hồ sơ nào")).toBeOnTheScreen();
    await fireEvent.press(screen.getByTestId("assistant-tag-medilab.test.report-12"));
    expect(screen.queryByTestId("assistant-tag-medilab.test.report-12")).not.toBeOnTheScreen();
  });
});

describe("period", () => {
  it("writes a slot's end by its time on the same day, and by its day and time on another", () => {
    const start = "2026-12-08T22:00+07:00";
    expect(period({ start, end: "2026-12-08T23:30+07:00" }, "en")).toMatch(/^Dec 8, 2026.* – 11:30\sPM$/);
    expect(period({ start, end: "2026-12-09T02:00+07:00" }, "en")).toMatch(/ – Dec 9, 2026.*02:00\sAM$/);
    expect(period(null, "en")).toBe("");
  });
});
