import { Component, t, useProps } from "@odoo/owl";

import { AssistantAction } from "../action/action";
import { AssistantGuide } from "../guide/guide";
import { AssistantLimit } from "../limit/limit";
import { AssistantSign } from "../sign/sign";
import { MarkdownText } from "../markdown_text/markdown_text";
import { AssistantQuestion } from "../question/question";
import { AssistantRecordList } from "../record_list/record_list";
import { recordKey } from "../records";
import { AssistantTimeline, timelineOf } from "../timeline/timeline";

// The states of a change the person has not made yet.
const OPEN = ["proposed", "waiting"];

// Whether steps show: a refused step is not shown.
function showsSteps(part) {
  return Boolean(part?.steps?.some((step) => step.state !== "refused"));
}

// Whether the card of where something is done says where: its steps or what to do instead. One that found no place
// only names the record and opens it, so the texts around it say what the assistant could not do.
function guideSays(part) {
  return Boolean(part?.guide && (part.guide.steps?.length || part.guide.instead));
}

// Whether what follows a text shows what the text leads in to: steps that show, unless they look up a card of where
// something is done that found no place, or a card that says where.
function leadsIn(next, after) {
  return (showsSteps(next) && !(after?.guide && !guideSays(after))) || guideSays(next);
}

// A line the assistant writes before it looks something up, such as what it is about to do, which the steps show, or
// before it asks, ending with the question its block asks again, or before the card of where it is done.
function isPreamble(part, next, after) {
  const text = part.text.trim();
  return !text.includes("\n") && (leadsIn(next, after) || (Boolean(next?.question) && text.endsWith("?")));
}

// A text without its last line when that line leads in to what comes after it, ending with a colon.
function withoutLeadIn(text) {
  const lines = text.trimEnd().split("\n");
  return lines.length > 1 && lines.at(-1).trim().endsWith(":") ? lines.slice(0, -1).join("\n") : text;
}

// A line the assistant writes just after the card of where it is done, which says again what the card shows.
function isGuideEcho(part, previous) {
  return guideSays(previous) && !part.text.trim().includes("\n");
}

// The blocks a reply shows, in order: its timeline where its plan, first steps or plan card is, its cards, guides,
// documents to sign and texts, then its questions; a text that is blank, leads in to what follows or speaks for a card
// is left out. A plan card is drawn in its timeline.
export function replyBlocks(reply, records = [], shownRecords = []) {
  const parts = reply.parts;
  const shown = new Set(shownRecords.map(recordKey));
  const card = parts.find((part) => part.action?.actions?.length)?.action;
  const timeline = timelineOf(reply, card);
  const blocks = [];
  const questions = [];
  let placed = !timeline;
  const place = () => {
    if (!placed) {
      blocks.push({ key: "timeline", timeline, card });
      placed = true;
    }
  };
  if (reply.plan.length) {
    place();
  }
  let stale = false;
  parts.forEach((part, index) => {
    if (part.action) {
      if (part.action === card) {
        place();
      } else {
        blocks.push({ key: index, action: part.action });
      }
      for (const record of part.action.records || []) {
        shown.add(recordKey(record));
      }
      stale = Boolean(part.action.decidedAt) || OPEN.includes(part.action.state);
    } else if (part.guide) {
      blocks.push({ key: index, guide: part.guide });
    } else if (part.sign) {
      blocks.push({ key: index, sign: part.sign });
    } else if (part.limit) {
      blocks.push({ key: index, limit: part.limit });
    } else if (part.list) {
      blocks.push({ key: index, list: part.list });
      for (const record of part.list) {
        shown.add(recordKey(record));
      }
    } else if (part.question) {
      questions.push({ key: index, question: part.question });
    } else if (part.steps) {
      place();
      stale = false;
    } else if (
      part.text?.trim() &&
      !stale &&
      !isPreamble(part, parts[index + 1], parts[index + 2]) &&
      !isGuideEcho(part, parts[index - 1])
    ) {
      const named = shown.size ? records.filter((record) => !shown.has(recordKey(record))) : records;
      const next = parts[index + 1];
      const text = leadsIn(next, parts[index + 2]) ? withoutLeadIn(part.text) : part.text;
      blocks.push({ key: index, text, last: index === parts.length - 1, records: named });
    }
  });
  const last = blocks.at(-1);
  if (!questions.length && !reply.phase && !reply.error && last?.text?.trim().endsWith("?")) {
    questions.push({ key: "answers", question: { kind: "yes_no", text: "", records: [], options: [] } });
  }
  return [...blocks, ...questions];
}

// Whether a reply shows anything: what it is doing while it streams, a block or why it failed. A reply that shows
// nothing is not drawn.
export function showsAnything(reply) {
  return Boolean(reply.phase || reply.error || replyBlocks(reply).length);
}

// The assistant's reply to a message: its timeline of the steps it ran, under its plan's steps when it keeps a plan,
// and of the changes of its plan card; its texts and the changes it proposed in order; and its state while it streams.
// A text written after a change is left out while the change waits, as the card speaks for it, and once the person
// made it. A done change is confirmed on its card by the system's sentence, worded from its result, which names its
// records as chips; a record a card shows is not shown again as a chip in the model's texts after it. A question ends
// the turn, so it ends the reply, after the steps run beside it. A reply that ends with a question in its text, asked
// without its answers, is given Yes and No, so a reply never stops at a question the person cannot answer with a click.
export class AssistantReply extends Component {
  static template = "sol_assistant.AssistantReply";
  static components = {
    AssistantAction,
    AssistantGuide,
    AssistantLimit,
    AssistantQuestion,
    AssistantRecordList,
    AssistantSign,
    AssistantTimeline,
    MarkdownText,
  };
  props = useProps({ reply: t.object(), records: t.array().optional([]), shown: t.array().optional([]) });

  get blocks() {
    return replyBlocks(this.props.reply, this.props.records, this.props.shown);
  }
}
