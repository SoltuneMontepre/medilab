import type {
  AssistantAction,
  AssistantEvent,
  AssistantGuide,
  AssistantLimit,
  AssistantMode,
  AssistantQuestionKind,
  AssistantRecord,
  AssistantSign,
} from "../../api";

// The app builds a conversation's messages from MediLab's events, the same way as the web's panel, from the answer of a
// message or of Do it and from a reopened conversation. A reply holds its plan, the checklist of a request of several
// steps, and its parts in order: its texts, lists of steps, changes, documents to sign, guides to where on the screens
// the person does what the assistant cannot, the limit it stopped at and the questions it asks. The conversation keeps
// the records the answers and the changes gave, by model and id, which its texts show as chips.

export interface Step {
  id: string;
  label: string;
  doneLabel: string;
  state: "running" | "done" | "refused" | "failed" | "skipped";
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
  /** A question of several records, with those ticked at first. */
  multiple: boolean;
  chosen: { model: string; id: number }[];
}

export type Part =
  | { text: string }
  | { steps: Step[] }
  | { action: ShownAction }
  | { sign: AssistantSign }
  | { guide: AssistantGuide }
  | { limit: AssistantLimit }
  | { question: Question };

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

/** The document to sign of the change, in whichever reply it is. */
export function findSign(conversation: Conversation, actionId: number): AssistantSign | null {
  for (const message of conversation.messages) {
    if (message.role !== "assistant") {
      continue;
    }
    const part = message.parts.find((found) => "sign" in found && found.sign.action_id === actionId);
    if (part && "sign" in part) {
      return part.sign;
    }
  }
  return null;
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
      // A step of a plan card's change ticks that change's line on the card, in whichever reply it is.
      if (event.action) {
        const line = findAction(conversation, event.action)?.actions?.[event.index ?? -1];
        if (line && event.state !== "refused") {
          line.state = event.state;
        }
        break;
      }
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
      // A later event of the same change changes its card. Do it changes it in whichever reply it is; a call that
      // proposes it again, such as the same change asked for once more, shows it in the reply that proposes it now.
      const known = findAction(conversation, event.action.id);
      if (known) {
        Object.assign(known, event.action);
        if (!event.decided && reply && !reply.parts.some((part) => "action" in part && part.action === known)) {
          for (const message of conversation.messages) {
            if (message.role === "assistant") {
              message.parts = message.parts.filter((part) => !("action" in part) || part.action !== known);
            }
          }
          reply.parts.push({ action: known });
          reply.phase = "thinking";
        }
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
          multiple: Boolean(event.multiple),
          chosen: event.chosen ?? [],
        },
      });
      break;
    case "answered": {
      // A typed message that answers the open question, with the records it names: the question marks them as chosen
      // and the message shows their chips.
      const person = conversation.messages.findLast((message): message is PersonMessage => message.role === "person");
      if (person) {
        person.records = event.records ?? [];
      }
      addRecords(conversation, event.records);
      break;
    }
    case "sign": {
      const { type: _type, ...sign } = event;
      reply?.parts.push({ sign });
      break;
    }
    case "guide":
      reply?.parts.push({ guide: event.guide });
      break;
    case "plan":
      if (reply) {
        reply.plan = event.steps;
        reply.phase = "thinking";
      }
      break;
    case "limit": {
      if (!reply) {
        break;
      }
      // A limit reached: its block says MediLab's sentence, which the text that ends a turn crossing it carries too,
      // so the text leaves it out while the block shows.
      const { type: _type, ...limit } = event;
      const last = reply.parts.at(-1);
      if (last && "text" in last && last.text.trimEnd().endsWith(limit.message)) {
        last.text = last.text.trimEnd().slice(0, -limit.message.length).trimEnd();
      }
      reply.parts.push({ limit });
      reply.phase = "written";
      break;
    }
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

/** A copy of the conversation with the events applied, then its last reply settled. With `decided`, the answer of a
 * Do it, the cards that come before the reply that goes on change where they are. */
export function applied(conversation: Conversation, events: AssistantEvent[], { decided = false } = {}): Conversation {
  const next: Conversation = JSON.parse(JSON.stringify(conversation));
  let replied = !decided;
  for (const event of events) {
    if (event.type === "person") {
      settle(next);
    }
    replied ||= event.type === "reply";
    reduce(next, event.type === "action" && !replied ? { ...event, decided: true } : event);
  }
  settle(next);
  return next;
}

/** Whether a turn was refused at once at a daily limit: it kept no message. */
export function refusedAtLimit(events: AssistantEvent[]): boolean {
  return events[0]?.type === "limit";
}

/** A stored conversation's messages, built from its events. */
export function replayed(
  conversation: { id: number; title: string; mode: AssistantMode },
  events: AssistantEvent[],
): Conversation {
  return applied({ ...conversation, messages: [], records: {} }, events);
}
