import type { AssistantRecord } from "../../api";
import { recordKey, type Question, type Reply, type ShownAction, type Step } from "./reducer";

// The states of a change the person has not made yet.
const OPEN = new Set(["proposed", "waiting"]);

/** Steps in a row that do the same, as one step with a count; it runs while one of them runs. */
export interface StepGroup {
  id: string;
  label: string;
  doneLabel: string;
  count: number;
  state: "running" | "done";
}

/** What a reply shows, in order: its texts with the records they may show as chips, its steps, its changes, then its
 * questions. */
export type Block =
  | { key: string; text: string; records: AssistantRecord[] }
  | { key: string; steps: StepGroup[] }
  | { key: string; action: ShownAction }
  | { key: string; question: Question };

// A refused step is left out: it is a read the person did not ask for, or a call the assistant corrects itself, and a
// change the person asked for that is refused shows on its card.
export function grouped(steps: Step[]): StepGroup[] {
  const groups: (Omit<StepGroup, "state"> & { states: Step["state"][] })[] = [];
  for (const step of steps.filter((found) => found.state !== "refused")) {
    const last = groups.at(-1);
    if (last?.label === step.label) {
      last.count += 1;
      last.states.push(step.state);
    } else {
      groups.push({ id: step.id, label: step.label, doneLabel: step.doneLabel, count: 1, states: [step.state] });
    }
  }
  return groups.map(({ states, ...group }) => ({ ...group, state: states.includes("running") ? "running" : "done" }));
}

/** What a step does while it runs, or did once it is done, with how many times. */
export function stepLabel(step: StepGroup): string {
  const label = step.state === "running" ? step.label : step.doneLabel;
  return step.count > 1 ? `${label} ×${step.count}` : label;
}

/** The steps of a finished reply named in one line, such as "Read your tasks, looked up records ×2". */
export function summarized(steps: StepGroup[]): string {
  return steps
    .map(stepLabel)
    .map((label, index) => (index ? label.charAt(0).toLowerCase() + label.slice(1) : label))
    .join(", ");
}

// A line the assistant writes before it looks something up, which the steps show, or a one-line question before the
// block that asks it.
function isPreamble(text: string, next: Reply["parts"][number] | undefined): boolean {
  const line = text.trim();
  return !line.includes("\n") && (Boolean(next && "steps" in next) || (Boolean(next && "question" in next) && line.endsWith("?")));
}

/** The blocks of a reply. A text written after a change is left out while the change waits, as the card speaks for it,
 * and once the person made it. A done change is confirmed under its card by the system's sentence, worded from its
 * result, which names its records as chips. A record a card shows is not a chip again in the model's texts after it, nor in `shown`, those of the reply before that went on after Do it. A finished reply whose text
 * ends with a question it asks without its answers is given Yes and No. */
export function blocksOf(reply: Reply, records: AssistantRecord[], shownBefore: AssistantRecord[] = []): Block[] {
  const shown = new Set(shownBefore.map(recordKey));
  const blocks: Block[] = [];
  const questions: Block[] = [];
  let stale = false;
  reply.parts.forEach((part, index) => {
    const key = String(index);
    if ("action" in part) {
      blocks.push({ key, action: part.action });
      if (part.action.state === "done" && part.action.confirmation) {
        blocks.push({ key: `${key}-confirmed`, text: part.action.confirmation, records });
      }
      part.action.records.forEach((record) => shown.add(recordKey(record)));
      stale = Boolean(part.action.decidedAt) || OPEN.has(part.action.state);
    } else if ("question" in part) {
      questions.push({ key, question: part.question });
    } else if ("steps" in part) {
      const steps = grouped(part.steps);
      if (steps.length) {
        blocks.push({ key, steps });
      }
      stale = false;
    } else if (!stale && !isPreamble(part.text, reply.parts[index + 1])) {
      blocks.push({ key, text: part.text, records: records.filter((record) => !shown.has(recordKey(record))) });
    }
  });
  const last = blocks.at(-1);
  if (!questions.length && !reply.phase && !reply.error && last && "text" in last && last.text.trim().endsWith("?")) {
    questions.push({
      key: "answers",
      question: { id: "answers", kind: "yes_no", text: "", records: [], options: [], value: "", placeholder: "" },
    });
  }
  return [...blocks, ...questions];
}

/** The records the cards of a reply show, which the reply that goes on after its Do it does not show again. */
export function cardRecords(reply: Reply): AssistantRecord[] {
  return reply.parts.flatMap((part) => ("action" in part ? part.action.records : []));
}
