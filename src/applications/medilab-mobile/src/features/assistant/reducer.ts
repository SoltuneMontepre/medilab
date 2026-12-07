import type { AssistantAction, AssistantEvent, AssistantMode, AssistantQuestionKind, AssistantRecord } from "../../api";

// The app builds a conversation's messages from MediLab's events, the same way as the web's panel, from the answer of a
// message or of Do it and from a reopened conversation. A reply holds its plan, the checklist of a request of several
// steps, and its parts in order: its texts, lists of steps, changes and the questions it asks. The conversation keeps
// the records the answers and the changes gave, by model and id, which its texts show as chips.

export interface Step {
  id: string;
  label: string;
  doneLabel: string;
  state: "running" | "done" | "refused";
}

export interface ShownAction extends AssistantAction {
  /** When the person made it with Do it, in UTC. */
  decidedAt?: string;
}

export interface Question {
  id: string;
  kind: AssistantQuestionKind;
  text: string;
  records: AssistantRecord[];
  options: string[];
  value: string;
  placeholder: string;
}

export type Part = { text: string } | { steps: Step[] } | { action: ShownAction } | { question: Question };

export interface PersonMessage {
  role: "person";
  id: number | string;
  text: string;
  records: AssistantRecord[];
  at: string;
  /** The change the person made with Do it, for the message that goes on after it, which is not shown. */
  action: number | false;
}

export interface Reply {
  role: "assistant";
  id: number | string;
  at: string;
  plan: { title: string; state: "pending" | "in_progress" | "completed" }[];
  parts: Part[];
  /** While the answer is awaited: thinking until a step or a text comes, reading while a step runs, writing while a
   * text is checked, then written; null once the turn ended. */
  phase: "thinking" | "reading" | "writing" | "written" | null;
  error: string;
}

export type Message = PersonMessage | Reply;

export interface Conversation {
  id: number | null;
  title: string;
  mode: AssistantMode;
  messages: Message[];
  records: Record<string, AssistantRecord>;
}

export function recordKey(record: { model: string; id: number }): string {
  return `${record.model}:${record.id}`;
}

function lastReply(conversation: Conversation): Reply | undefined {
  return conversation.messages.findLast((message): message is Reply => message.role === "assistant");
}

export function findAction(conversation: Conversation, id: number): ShownAction | null {
  for (const message of conversation.messages) {
    if (message.role !== "assistant") {
      continue;
    }
    const part = message.parts.find((found) => "action" in found && found.action.id === id);
    if (part && "action" in part) {
      return part.action;
    }
  }
  return null;
}

function addRecords(conversation: Conversation, records: AssistantRecord[] | undefined) {
  for (const record of records ?? []) {
    conversation.records[recordKey(record)] = record;
  }
}

function findStep(reply: Reply, id: string): Step | undefined {
  return reply.parts.flatMap((part) => ("steps" in part ? part.steps : [])).find((step) => step.id === id);
}

/** Applies one event to the conversation. */
export function reduce(conversation: Conversation, event: AssistantEvent) {
  const reply = lastReply(conversation);
  switch (event.type) {
    case "person": {
      const decided = event.action ? findAction(conversation, event.action) : null;
      if (decided) {
        decided.decidedAt = event.at;
      }
      conversation.messages.push({
        role: "person",
        id: event.id,
        text: event.text,
        records: event.records ?? [],
        at: event.at,
        action: event.action || false,
      });
      break;
    }
    case "reply":
      conversation.messages.push({
        role: "assistant",
        id: event.id,
        at: event.at,
        plan: [],
        parts: [],
        phase: "thinking",
        error: "",
      });
      break;
    case "writing":
      if (reply) {
        reply.phase = "writing";
      }
      break;
    case "text":
      // A text comes whole, once it is checked: each round's text is a part of its own.
      if (reply) {
        reply.parts.push({ text: event.text });
        reply.phase = "written";
      }
      break;
    case "step": {
      if (!reply) {
        break;
      }
      const known = findStep(reply, event.id);
      if (known) {
        known.state = event.state;
      } else {
        // A step run beside a question joins the steps before it: the question ends the reply.
        const step = { id: event.id, label: event.label, doneLabel: event.done_label || event.label, state: event.state };
        const last = reply.parts.findLast((part) => !("question" in part));
        if (last && "steps" in last) {
          last.steps.push(step);
        } else {
          reply.parts.push({ steps: [step] });
        }
      }
      reply.phase = event.state === "running" ? "reading" : "thinking";
      break;
    }
    case "action": {
      // A later event of the same change changes its card, in whichever reply it is.
      const known = findAction(conversation, event.action.id);
      if (known) {
        Object.assign(known, event.action);
      } else if (reply) {
        reply.parts.push({ action: { ...event.action } });
        reply.phase = "thinking";
      }
      addRecords(conversation, event.action.records);
      break;
    }
    case "records":
      addRecords(conversation, event.records);
      break;
    case "question":
      reply?.parts.push({
        question: {
          id: event.id,
          kind: event.kind,
          text: event.text,
          records: event.records,
          options: event.options,
          value: event.value,
          placeholder: event.placeholder,
        },
      });
      break;
    case "plan":
      if (reply) {
        reply.plan = event.steps;
        reply.phase = "thinking";
      }
      break;
    case "error":
      if (reply) {
        reply.error = event.message;
      }
      break;
    case "title":
      conversation.title = event.title;
      break;
    case "done":
      break;
  }
}

/** The end of a reply: it is no longer awaited, and a reply that shows nothing is left out. */
export function settle(conversation: Conversation) {
  const reply = lastReply(conversation);
  if (!reply) {
    return;
  }
  reply.phase = null;
  if (!reply.parts.length && !reply.plan.length && !reply.error) {
    conversation.messages.splice(conversation.messages.indexOf(reply), 1);
  }
}

/** A copy of the conversation with the events applied, then its last reply settled. */
export function applied(conversation: Conversation, events: AssistantEvent[]): Conversation {
  const next: Conversation = JSON.parse(JSON.stringify(conversation));
  for (const event of events) {
    if (event.type === "person") {
      settle(next);
    }
    reduce(next, event);
  }
  settle(next);
  return next;
}

/** A stored conversation's messages, built from its events. */
export function replayed(
  conversation: { id: number; title: string; mode: AssistantMode },
  events: AssistantEvent[],
): Conversation {
  return applied({ ...conversation, messages: [], records: {} }, events);
}
