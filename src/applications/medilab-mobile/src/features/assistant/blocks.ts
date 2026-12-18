import type { AssistantGuide, AssistantLimit, AssistantRecord, AssistantSign } from "../../api";
import { recordKey, type Part, type Question, type Reply, type ShownAction, type Step } from "./reducer";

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

/** What a reply shows, in order: its texts with the records they may show as chips, its steps, its changes, its
 * documents to sign, its guides and the limit it stopped at, then its questions. */
export type Block =
  | { key: string; text: string; records: AssistantRecord[] }
  | { key: string; steps: StepGroup[] }
  | { key: string; action: ShownAction }
  | { key: string; sign: AssistantSign }
  | { key: string; guide: AssistantGuide }
  | { key: string; limit: AssistantLimit }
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

function showsSteps(part: Part | undefined): boolean {
  return Boolean(part && "steps" in part && part.steps.some((step) => step.state !== "refused"));
}

// Whether the card of where something is done says where: its steps or what to do instead. One that found no place
// only names the record, so the texts around it say what the assistant could not do.
function guideSays(part: Part | undefined): boolean {
  return Boolean(part && "guide" in part && (part.guide.steps?.length || part.guide.instead));
}

// Whether what follows a text shows what the text leads in to: steps that show, unless they look up a card of where
// something is done that found no place, or a card that says where.
function leadsIn(next: Part | undefined, after: Part | undefined): boolean {
  return (showsSteps(next) && !(after && "guide" in after && !guideSays(after))) || guideSays(next);
}

// A line the assistant writes before it looks something up, which the steps show, or before it asks, ending with the
// question its block asks again, or before the card of where it is done.
function isPreamble(text: string, next: Part | undefined, after: Part | undefined): boolean {
  const line = text.trim();
  return !line.includes("\n") && (leadsIn(next, after) || (Boolean(next && "question" in next) && line.endsWith("?")));
}

// A text without its last line when that line leads in to what comes after it, ending with a colon.
function withoutLeadIn(text: string): string {
  const lines = text.trimEnd().split("\n");
  return lines.length > 1 && lines.at(-1)?.trim().endsWith(":") ? lines.slice(0, -1).join("\n") : text;
}

// A line the assistant writes just after the card of where it is done, which says again what the card shows.
function isGuideEcho(text: string, previous: Part | undefined): boolean {
  return guideSays(previous) && !text.trim().includes("\n");
}

/** The blocks of a reply. A text that is blank or leads in to what follows is left out, and so is a text written after
 * a change while the change waits, as the card speaks for it, and once the person made it. A done change is confirmed
 * under its card by the system's sentence, worded from its result, which names its records as chips. A record a card
 * shows is not a chip again in the model's texts after it, nor in `shownBefore`, those of the reply before that went on
 * after Do it. A finished reply whose text ends with a question it asks without its answers is given Yes and No. */
export function blocksOf(reply: Reply, records: AssistantRecord[], shownBefore: AssistantRecord[] = []): Block[] {
  const shown = new Set(shownBefore.map(recordKey));
  const blocks: Block[] = [];
  const questions: Block[] = [];
  const parts = reply.parts;
  let stale = false;
  parts.forEach((part, index) => {
    const key = String(index);
    if ("action" in part) {
      blocks.push({ key, action: part.action });
      if (part.action.state === "done" && part.action.confirmation) {
        blocks.push({ key: `${key}-confirmed`, text: part.action.confirmation, records });
      }
      recordsOfCard(part.action).forEach((record) => shown.add(recordKey(record)));
      stale = Boolean(part.action.decidedAt) || OPEN.has(part.action.state);
    } else if ("sign" in part) {
      blocks.push({ key, sign: part.sign });
    } else if ("guide" in part) {
      blocks.push({ key, guide: part.guide });
    } else if ("limit" in part) {
      blocks.push({ key, limit: part.limit });
    } else if ("question" in part) {
      questions.push({ key, question: part.question });
    } else if ("steps" in part) {
      const steps = grouped(part.steps);
      if (steps.length) {
        blocks.push({ key, steps });
      }
      stale = false;
    } else if (
      part.text.trim() &&
      !stale &&
      !isPreamble(part.text, parts[index + 1], parts[index + 2]) &&
      !isGuideEcho(part.text, parts[index - 1])
    ) {
      const text = leadsIn(parts[index + 1], parts[index + 2]) ? withoutLeadIn(part.text) : part.text;
      blocks.push({ key, text, records: records.filter((record) => !shown.has(recordKey(record))) });
    }
  });
  const last = blocks.at(-1);
  if (!questions.length && !reply.phase && !reply.error && last && "text" in last && last.text.trim().endsWith("?")) {
    questions.push({
      key: "answers",
      question: {
        id: "answers",
        kind: "yes_no",
        text: "",
        records: [],
        options: [],
        value: "",
        placeholder: "",
        multiple: false,
        chosen: [],
      },
    });
  }
  return [...blocks, ...questions];
}

/** Whether a reply shows anything: what it is doing while it is awaited, its plan, a block or why it failed. A reply
 * that shows nothing is not drawn. */
export function showsAnything(reply: Reply): boolean {
  const working = reply.phase === "thinking" || reply.phase === "writing";
  return working || Boolean(reply.error) || reply.plan.length > 0 || blocksOf(reply, []).length > 0;
}

// The records a card reports it made or changed, its own and those of each change of a plan's card.
function recordsOfCard(action: ShownAction): AssistantRecord[] {
  return [...action.records, ...(action.actions ?? []).flatMap((line) => line.records)];
}

/** The records the cards of a reply show, which the reply that goes on after its Do it does not show again. */
export function cardRecords(reply: Reply): AssistantRecord[] {
  return reply.parts.flatMap((part) => ("action" in part ? recordsOfCard(part.action) : []));
}
