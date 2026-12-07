// The panel builds a conversation's messages from the server's events, the same way while a turn streams and when a
// conversation is opened. A reply holds its plan, the checklist of a request of several steps, and its parts, its texts,
// lists of steps, actions and the questions it asks the person, in order. Its phase, while it streams, is thinking until
// words or a step come, reading while a step runs, then writing. The conversation keeps the records the answers and the
// actions gave, by model and id, which its texts show as chips. The person's message that makes a change with Do it is
// not shown: its card shows when they made it.

import { recordKey } from "./records";

function lastReply(conversation) {
  return conversation.messages.findLast((message) => message.role === "assistant");
}

function findAction(conversation, id) {
  for (const message of conversation.messages) {
    const part = message.parts?.find((found) => found.action?.id === id);
    if (part) {
      return part.action;
    }
  }
  return null;
}

function addRecords(conversation, records) {
  conversation.records ||= {};
  for (const record of records || []) {
    conversation.records[recordKey(record)] = record;
  }
}

function findStep(reply, id) {
  return reply.parts.flatMap((part) => part.steps || []).find((step) => step.id === id);
}

export function reduce(conversation, event) {
  const reply = lastReply(conversation);
  switch (event.type) {
    case "person": {
      const decided = event.action ? findAction(conversation, event.action) : null;
      if (decided) {
        decided.decidedAt = event.at;
      }
      conversation.messages.push({
        id: event.id,
        role: "person",
        text: event.text,
        images: event.images,
        records: event.records || [],
        at: event.at,
        action: event.action || false,
        decided,
      });
      break;
    }
    case "reply":
      conversation.messages.push({
        id: event.id,
        role: "assistant",
        at: event.at,
        plan: [],
        parts: [],
        phase: "thinking",
        error: "",
      });
      break;
    case "text": {
      // The words of a later round, after a step, start a new part.
      const last = reply.parts.at(-1);
      if (reply.phase === "writing" && last?.text !== undefined) {
        last.text += event.text;
      } else {
        reply.parts.push({ text: event.text });
      }
      reply.phase = "writing";
      break;
    }
    case "step": {
      const known = findStep(reply, event.id);
      if (known) {
        known.state = event.state;
      } else {
        // A step run beside a question joins the steps before it: the question ends the reply.
        const step = { id: event.id, label: event.label, doneLabel: event.done_label || event.label, state: event.state };
        const last = reply.parts.findLast((part) => !part.question);
        if (last?.steps) {
          last.steps.push(step);
        } else {
          reply.parts.push({ steps: [step] });
        }
      }
      reply.phase = event.state === "running" ? "reading" : "thinking";
      break;
    }
    case "action": {
      // A later event of the same action changes its card, in whichever reply it is.
      const known = findAction(conversation, event.action.id);
      if (known) {
        Object.assign(known, event.action);
      } else {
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
      reply.parts.push({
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
      reply.plan = event.steps;
      reply.phase = "thinking";
      break;
    case "error":
      reply.error = event.message;
      break;
    case "title":
      conversation.title = event.title;
      break;
  }
}

// The end of a reply: it no longer streams, and a reply that shows nothing is left out.
export function settle(conversation) {
  const reply = lastReply(conversation);
  if (!reply) {
    return;
  }
  reply.phase = null;
  if (!reply.parts.length && !reply.plan.length && !reply.error) {
    conversation.messages.splice(conversation.messages.indexOf(reply), 1);
  }
}

// A stored conversation's messages, built from its events.
export function replay(conversation, events) {
  conversation.messages = [];
  conversation.records = {};
  for (const event of events) {
    if (event.type === "person") {
      settle(conversation);
    }
    reduce(conversation, event);
  }
  settle(conversation);
  return conversation;
}
