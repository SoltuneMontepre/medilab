// The panel builds a conversation's messages from the server's events, the same way while a turn streams and when a
// conversation is opened. A reply holds its plan, the checklist of a request of several steps, and its parts, its texts,
// lists of steps, actions, guides to where on the screens the person does what the assistant cannot, documents to sign, and the questions it asks the person, in order. Its phase, while it streams, is thinking until
// a step or a text comes, reading while a step runs, writing while a text is checked, then written. The conversation keeps the records the answers and the
// actions gave, by model and id, which its texts show as chips. The person's message that makes a change with Do it is
// not shown: its card shows when they made it.

import { eventChips, freshenChips, recordKey } from "./records";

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
  // A chip an event brings shows its record as it is now, so the chips drawn before of the same record take its status;
  // a message the person sent keeps its tags as they were.
  const fresh = eventChips(event);
  freshenChips(
    [conversation.records, conversation.messages.filter((message) => message.role !== "person")],
    fresh
  );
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
        files: event.files || [],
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
    case "writing":
      reply.phase = "writing";
      break;
    case "text":
      // A text comes whole, once it is checked: each round's text is a part of its own.
      reply.parts.push({ text: event.text });
      reply.phase = "written";
      break;
    case "step": {
      // A step of a plan card's change ticks that change's line on the card, in whichever reply it is.
      if (event.action) {
        const line = findAction(conversation, event.action)?.actions?.[event.index];
        if (line) {
          line.state = event.state;
          line.step = event.state === "running" ? event.label : event.done_label || event.label;
        }
        break;
      }
      const known = findStep(reply, event.id);
      if (known) {
        known.state = event.state;
        known.detail = event.detail || known.detail;
      } else {
        // A step run beside a question joins the steps before it: the question ends the reply. A step run while a plan
        // is kept ticks under the plan's step in progress.
        const step = {
          id: event.id,
          kind: event.kind || "read",
          label: event.label,
          doneLabel: event.done_label || event.label,
          detail: event.detail || "",
          state: event.state,
          plan: reply.plan.findIndex((item) => item.state === "in_progress"),
        };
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
      // A later event of the same action changes its card. Do it changes it in whichever reply it is; a call that
      // proposes it again, such as the same change asked for once more, shows it in the reply that proposes it now.
      const known = findAction(conversation, event.action.id);
      if (known) {
        Object.assign(known, event.action);
        if (!event.decided && !reply.parts.some((part) => part.action === known)) {
          for (const message of conversation.messages.filter((found) => found.parts)) {
            message.parts = message.parts.filter((part) => part.action !== known);
          }
          reply.parts.push({ action: known });
          reply.phase = "thinking";
        }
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
          multiple: Boolean(event.multiple),
          chosen: event.chosen || [],
        },
      });
      break;
    case "answered": {
      // A typed message that answers the open question, with the record it names: the question marks it as chosen and
      // the message shows its chip while the reply streams.
      const person = conversation.messages.findLast((message) => message.role === "person");
      if (person) {
        person.records = event.records || [];
      }
      addRecords(conversation, event.records);
      break;
    }
    case "sign":
      reply.parts.push({
        sign: {
          actionId: event.action_id,
          model: event.model,
          id: event.id,
          title: event.title,
          blocked: event.blocked,
          needs: event.needs,
          state: event.state,
        },
      });
      break;
    case "guide":
      reply.parts.push({ guide: event.guide });
      break;
    case "plan":
      reply.plan = event.steps;
      reply.phase = "thinking";
      break;
    case "limit": {
      // A limit reached: its block says MediLab's sentence, which the text that ends a turn crossing it carries too,
      // so the text leaves it out while the block shows.
      const last = reply.parts.at(-1);
      if (last?.text?.trimEnd().endsWith(event.message)) {
        last.text = last.text.trimEnd().slice(0, -event.message.length).trimEnd();
      }
      reply.parts.push({ limit: { ...event } });
      reply.phase = "written";
      break;
    }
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
