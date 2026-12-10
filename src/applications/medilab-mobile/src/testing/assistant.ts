import type { AssistantAction, AssistantEvent, AssistantPlanLine, AssistantRecord } from "../api";

// The events of the assistant's turns as sol_assistant's services/turn/events.py builds them, with the summaries of
// services/parts/summaries.py, for Võ Văn Tài of sample delivery, who claims two collection tasks.

export const AT = "2026-12-10 02:15:00";

export function chip(values: Partial<AssistantRecord> = {}): AssistantRecord {
  return {
    model: "medilab.task",
    id: 7,
    type: "Công việc",
    icon: "",
    code: "TASK-0007",
    name: "Lấy mẫu nước Công ty An Phú",
    status: "Đang mở",
    ...values,
  };
}

export const FIRST_TASK = chip();
export const SECOND_TASK = chip({ id: 8, code: "TASK-0008", name: "Lấy mẫu nước Công ty Bình Minh" });

/** A line of a plan's card, as `line_values` gives it. */
export function planLine(values: Partial<AssistantPlanLine> = {}): AssistantPlanLine {
  return {
    id: 41,
    operation: "task.claim",
    label: "Nhận công việc",
    running_label: "Nhận công việc",
    done_label: "Đã nhận công việc",
    summary: {
      kind: "fields",
      document: { model: "medilab.task", id: 7, name: "TASK-0007" },
      changes: [{ field: "Người thực hiện", before: "", after: "Võ Văn Tài" }],
    },
    state: "proposed",
    confirmation: "",
    records: [],
    message: "",
    ...values,
  };
}

/** The card of a plan of two claims, as `action_values` gives a plan's first action. */
export function planCard(values: Partial<AssistantAction> = {}): AssistantAction {
  return {
    id: 41,
    operation: "task.claim",
    label: "Thực hiện 2 thay đổi",
    running_label: "Thực hiện 2 thay đổi",
    done_label: "Đã thực hiện 2 thay đổi",
    summary: null,
    state: "proposed",
    result: null,
    confirmation: "",
    records: [],
    actions: [
      planLine(),
      planLine({
        id: 42,
        summary: {
          kind: "fields",
          document: { model: "medilab.task", id: 8, name: "TASK-0008" },
          changes: [{ field: "Người thực hiện", before: "", after: "Võ Văn Tài" }],
        },
      }),
    ],
    ...values,
  };
}

/** A change on its own, as `action_values` gives it. */
export function action(values: Partial<AssistantAction> = {}): AssistantAction {
  return {
    id: 51,
    operation: "task.update",
    label: "Sửa công việc",
    running_label: "Sửa công việc",
    done_label: "Đã sửa công việc",
    summary: {
      kind: "fields",
      document: { model: "medilab.task", id: 7, name: "TASK-0007" },
      changes: [{ field: "Hạn chót", before: "2026-12-10 09:00", after: "2026-12-11 09:00" }],
    },
    state: "proposed",
    result: null,
    confirmation: "",
    records: [],
    ...values,
  };
}

/** The steps of a plan's Do it whose first line is refused, as `plan_step` gives them. */
export function refusedPlanSteps(): AssistantEvent[] {
  const step = (index: number, state: "running" | "done" | "failed" | "skipped"): AssistantEvent => ({
    type: "step",
    id: `plan-41-${index}`,
    kind: "work",
    label: "Nhận công việc",
    done_label: "Đã nhận công việc",
    state,
    action: 41,
    index,
  });
  return [step(0, "running"), step(0, "failed"), step(1, "skipped")];
}

export const REFUSED = "Công việc này đã có người nhận.";

/** The card once its first line was refused and the second not attempted. */
export function refusedPlan(): AssistantAction {
  const [first, second] = planCard().actions ?? [];
  return planCard({
    state: "refused",
    actions: [
      { ...first, state: "failed", message: REFUSED },
      { ...second, state: "skipped" },
    ],
  });
}

/** The person's message that goes on after Do it, and the start of the reply, as `went_on` gives them. */
export function wentOn(actionId: number, messageId = 90): AssistantEvent[] {
  return [
    { type: "person", id: messageId, text: "", images: [], records: [], at: AT, action: actionId },
    { type: "reply", id: `reply-${messageId}`, at: AT },
  ];
}

export const LIMIT_MESSAGE = "Bạn đã dùng hết hạn mức trợ lý hôm nay. Hạn mức tính lại lúc 07:00.";

/** The limit a person is past, as `limits.reached()` gives it. */
export function limit(values: Partial<Extract<AssistantEvent, { type: "limit" }>> = {}): AssistantEvent {
  return {
    type: "limit",
    scope: "person",
    used: 200000,
    limit: 200000,
    resets_at: "2026-12-11 00:00:00",
    request: null,
    can_request: true,
    message: LIMIT_MESSAGE,
    ...values,
  };
}

export const DONE: AssistantEvent = { type: "done", usage: { person: 100, laboratory: 40 } };
