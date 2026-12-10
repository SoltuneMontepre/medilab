import type { AssistantEvent } from "../../api";
import {
  AT,
  DONE,
  FIRST_TASK,
  LIMIT_MESSAGE,
  SECOND_TASK,
  limit,
  planCard,
  refusedPlan,
  refusedPlanSteps,
  wentOn,
} from "../../testing/assistant";
import { blocksOf, showsAnything } from "./blocks";
import { applied, reduce, refusedAtLimit, replayed, type Conversation, type Reply } from "./reducer";

const START = { id: 5, title: "Nhận việc lấy mẫu", mode: "ask_first" as const };

function person(id: number, text: string): AssistantEvent {
  return { type: "person", id, text, images: [], records: [], at: AT, action: false };
}

function reply(id: number): AssistantEvent {
  return { type: "reply", id: `reply-${id}`, at: AT };
}

function replies(conversation: Conversation): Reply[] {
  return conversation.messages.filter((message): message is Reply => message.role === "assistant");
}

describe("the assistant's reducer", () => {
  it("shows the limit a turn is refused at, without a reply left empty", () => {
    const events = [limit(), DONE];
    // The phone shows the person's message and the reply under way before MediLab answers.
    const before: Conversation = { ...START, messages: [], records: {} };
    reduce(before, person(1, "Nhận hai việc"));
    reduce(before, reply(1));

    const shown = applied(before, events);

    expect(refusedAtLimit(events)).toBe(true);
    const [answer] = replies(shown);
    expect(answer.parts).toEqual([{ limit: expect.objectContaining({ scope: "person", message: LIMIT_MESSAGE }) }]);
    expect(blocksOf(answer, [])).toEqual([{ key: "0", limit: expect.objectContaining({ message: LIMIT_MESSAGE }) }]);
  });

  it("leaves MediLab's sentence out of the text of a turn that crossed the limit", () => {
    const shown = replayed(START, [
      person(1, "Tóm tắt việc hôm nay"),
      reply(1),
      { type: "text", text: `Bạn có 3 việc đang mở.\n\n${LIMIT_MESSAGE}` },
      limit({ request: { id: 3, state: "requested" } }),
      DONE,
    ]);

    expect(replies(shown)[0].parts).toEqual([
      { text: "Bạn có 3 việc đang mở." },
      { limit: expect.objectContaining({ request: { id: 3, state: "requested" } }) },
    ]);
  });

  it("shows the answer of guide.where after its step", () => {
    const guide = {
      subject: "Huỷ phiếu yêu cầu thử nghiệm",
      record: null,
      instead: "",
      steps: [{ label: "Mở Phiếu yêu cầu thử nghiệm" }, { label: "Bấm Huỷ" }],
      reachable: true,
      reason: "",
    };
    const shown = replayed(START, [
      person(1, "Huỷ phiếu này ở đâu?"),
      reply(1),
      { type: "text", text: "Để mình tìm chỗ làm." },
      { type: "step", id: "call-1", label: "Tìm chỗ làm", done_label: "Đã tìm chỗ làm", state: "running" },
      { type: "step", id: "call-1", label: "Tìm chỗ làm", done_label: "Đã tìm chỗ làm", state: "done" },
      { type: "guide", id: "call-1", guide },
      { type: "text", text: "Bạn làm theo các bước trên nhé." },
      DONE,
    ]);

    const blocks = blocksOf(replies(shown)[0], []);
    // The lead-in is shown by the steps and the line after the guide says it again: neither is shown.
    expect(blocks.map((block) => Object.keys(block)[1])).toEqual(["steps", "guide"]);
    expect(blocks[1]).toEqual({ key: "2", guide });
  });

  it("marks a typed answer as the open question's answer, with each record it names", () => {
    const shown = replayed(START, [
      person(1, "Nhận việc lấy mẫu nước"),
      reply(1),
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
        chosen: [{ model: FIRST_TASK.model, id: FIRST_TASK.id }],
      },
      DONE,
      person(2, "cả hai"),
      { type: "answered", question: "resolve", records: [FIRST_TASK, SECOND_TASK] },
      reply(2),
      { type: "text", text: "Mình đã chuẩn bị." },
      DONE,
    ]);

    expect(shown.messages[2]).toMatchObject({ role: "person", text: "cả hai", records: [FIRST_TASK, SECOND_TASK] });
    expect(replies(shown)[0].parts[0]).toMatchObject({ question: { multiple: true, chosen: [{ id: 7 }] } });
  });

  it("ticks a plan card's lines as Do it makes them, failed and not attempted included", () => {
    const before = replayed(START, [
      person(1, "Nhận hai việc"),
      reply(1),
      { type: "action", action: planCard() },
      DONE,
    ]);

    const shown = applied(
      before,
      [...refusedPlanSteps(), { type: "action", action: refusedPlan() }, ...wentOn(41), DONE],
      { decided: true },
    );

    const [card] = replies(shown);
    expect(card.parts).toHaveLength(1);
    const action = "action" in card.parts[0] ? card.parts[0].action : null;
    expect(action?.decidedAt).toBe(AT);
    expect(action?.state).toBe("refused");
    expect(action?.actions?.map((line) => [line.state, line.message])).toEqual([
      ["failed", "Công việc này đã có người nhận."],
      ["skipped", ""],
    ]);
    // The reply that goes on shows nothing, so it is left out, and the plan's steps are not drawn as steps of a reply.
    expect(replies(shown)).toHaveLength(1);
    expect(
      replies(shown)
        .flatMap((found) => found.parts)
        .some((part) => "steps" in part),
    ).toBe(false);
  });

  it("keeps a reply that goes on after Do it only when it shows something", () => {
    const before = replayed(START, [
      person(1, "Nhận hai việc"),
      reply(1),
      { type: "action", action: planCard() },
      DONE,
    ]);

    const shown = applied(before, [{ type: "action", action: planCard({ state: "done" }) }, ...wentOn(41)], {
      decided: true,
    });

    expect(shown.messages.map((message) => message.role)).toEqual(["person", "assistant", "person"]);
    expect(
      shown.messages.filter((message) => message.role === "assistant").every((found) => showsAnything(found)),
    ).toBe(true);
  });

  it("moves a change proposed again into the reply that proposes it", () => {
    const first = replayed(START, [person(1, "Nhận hai việc"), reply(1), { type: "action", action: planCard() }, DONE]);

    const shown = applied(first, [person(2, "Nhận lại hai việc đó"), reply(2), { type: "action", action: planCard() }]);

    // The reply that proposed it first shows nothing now, so it is not drawn.
    expect(replies(shown).map((found) => [found.id, found.parts.length, showsAnything(found)])).toEqual([
      ["reply-1", 0, false],
      ["reply-2", 1, true],
    ]);
  });
});
