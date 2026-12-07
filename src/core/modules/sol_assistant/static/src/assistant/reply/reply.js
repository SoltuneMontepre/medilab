import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

import { AssistantAction } from "../action/action";
import { AssistantGuide } from "../guide/guide";
import { AssistantSign } from "../sign/sign";
import { MarkdownText } from "../markdown_text/markdown_text";
import { AssistantPlan, stepLabel } from "../plan/plan";
import { AssistantQuestion } from "../question/question";
import { recordKey } from "../records";

// The states of a change the person has not made yet.
const OPEN = ["proposed", "waiting"];
// The blocks a reply can end in that its steps stay open above: a card or a question.
const ENDINGS = ["action", "guide", "sign", "question"];

// Consecutive reads that do the same thing, as one step with a count; it runs while one of them runs. What was worked
// out or drafted stays a step of its own, with what it found. A refused step is left out: it is a read the person did
// not ask for, or a call the assistant corrects itself, and a change the person asked for that is refused shows on its
// card.
function grouped(steps) {
  const groups = [];
  for (const step of steps.filter((found) => found.state !== "refused")) {
    const last = groups.at(-1);
    if (step.kind === "read" && last?.kind === "read" && last.label === step.label && last.plan === step.plan) {
      last.count += 1;
      last.states.push(step.state);
    } else {
      const { state, ...shown } = step;
      groups.push({ ...shown, count: 1, states: [state] });
    }
  }
  return groups.map(({ states, ...group }) => ({ ...group, state: states.includes("running") ? "running" : "done" }));
}

// The steps of a finished reply named in one line, such as "Read your tasks, looked up records ×2".
function summarized(labels) {
  return labels.map((label, index) => (index ? label.charAt(0).toLowerCase() + label.slice(1) : label)).join(", ");
}

// A line the assistant writes before it looks something up, such as what it is about to do, which the steps show, or
// before it asks, ending with the question its block asks again, or before the card of where it is done.
function isPreamble(part, next) {
  const text = part.text.trim();
  return (
    !text.includes("\n") &&
    (Boolean(next?.steps) || Boolean(next?.guide) || (Boolean(next?.question) && text.endsWith("?")))
  );
}

// A text without its last line when that line leads in to what comes after it, ending with a colon.
function withoutLeadIn(text) {
  const lines = text.trimEnd().split("\n");
  return lines.length > 1 && lines.at(-1).trim().endsWith(":") ? lines.slice(0, -1).join("\n") : text;
}

// A line the assistant writes just after the card of where it is done, which says again what the card shows.
function isGuideEcho(part, previous) {
  return Boolean(previous?.guide) && !part.text.trim().includes("\n");
}

// The blocks a reply shows, in order: its steps, cards, guides, documents to sign and texts, then its questions; a
// text that is blank, leads in to what follows or speaks for a card is left out.
export function replyBlocks(reply, records = [], shownRecords = []) {
  const parts = reply.parts;
  const shown = new Set(shownRecords.map(recordKey));
  const blocks = [];
  const questions = [];
  let stale = false;
  parts.forEach((part, index) => {
    if (part.action) {
      blocks.push({ key: index, action: part.action });
      for (const record of part.action.records || []) {
        shown.add(recordKey(record));
      }
      stale = Boolean(part.action.decidedAt) || OPEN.includes(part.action.state);
    } else if (part.guide) {
      blocks.push({ key: index, guide: part.guide });
    } else if (part.sign) {
      blocks.push({ key: index, sign: part.sign });
    } else if (part.question) {
      questions.push({ key: index, question: part.question });
    } else if (part.steps) {
      const steps = grouped(part.steps);
      if (steps.length && !reply.plan.length) {
        blocks.push({
          key: index,
          steps,
          count: _t("%s steps", steps.length),
          summary: summarized(steps.map((step) => stepLabel(step))),
        });
      }
      stale = false;
    } else if (
      part.text?.trim() &&
      !stale &&
      !isPreamble(part, parts[index + 1]) &&
      !isGuideEcho(part, parts[index - 1])
    ) {
      const named = shown.size ? records.filter((record) => !shown.has(recordKey(record))) : records;
      const next = parts[index + 1];
      const text = next?.guide || next?.steps ? withoutLeadIn(part.text) : part.text;
      blocks.push({ key: index, text, last: index === parts.length - 1, records: named });
    }
  });
  const last = blocks.at(-1);
  if (!questions.length && !reply.phase && !reply.error && last?.text?.trim().endsWith("?")) {
    questions.push({ key: "answers", question: { kind: "yes_no", text: "", records: [], options: [] } });
  }
  const all = [...blocks, ...questions];
  const ending = all.at(-1);
  const open = Boolean(ending && ENDINGS.some((kind) => ending[kind]));
  for (const block of all) {
    block.open = Boolean(block.steps) && open;
  }
  return all;
}

// Whether a reply shows anything: what it is doing while it streams, its plan, a block or why it failed. A reply
// that shows nothing is not drawn.
export function showsAnything(reply) {
  return Boolean(reply.phase || reply.error || reply.plan.length || replyBlocks(reply).length);
}

// The assistant's reply to a message: its plan, its texts, the steps it ran and the changes it proposed in order, and its
// state while it streams. A done change is confirmed on its card. The steps are one checklist: under the plan's steps when the reply keeps a plan, otherwise
// where they ran, left open above the card or question the reply ends in and folded into one line above a text. A text written after a change is left out while the change waits, as the card speaks for it,
// and once the person made it. A done change is confirmed under its card by the system's sentence, worded from its
// result, which names its records as chips; a record a card shows is not shown again as a chip in the model's texts
// after it. A question ends the turn, so it ends the reply, after the steps run beside
// it. A reply that ends with a question in its text, asked without its answers, is given Yes and
// No, so a reply never stops at a question the person cannot answer with a click.
export class AssistantReply extends Component {
  static template = "sol_assistant.AssistantReply";
  static components = { AssistantAction, AssistantGuide, AssistantPlan, AssistantQuestion, AssistantSign, MarkdownText };
  props = useProps({ reply: t.object(), records: t.array().optional([]), shown: t.array().optional([]) });

  setup() {
    this.local = proxy({ open: [] });
  }

  get blocks() {
    return replyBlocks(this.props.reply, this.props.records, this.props.shown);
  }

  // The plan's steps, each with the steps that ran while it was in progress.
  get plan() {
    const steps = grouped(this.props.reply.parts.flatMap((part) => part.steps || []));
    return this.props.reply.plan.map((item, index) => ({
      ...item,
      // A step run before the plan was kept ticks under its first step.
      steps: steps.filter((step) => Math.max(step.plan, 0) === index),
    }));
  }

  stepLabel(step) {
    return stepLabel(step);
  }

  isOpen(key) {
    return this.local.open.includes(key);
  }

  toggle(key) {
    const index = this.local.open.indexOf(key);
    if (index === -1) {
      this.local.open.push(key);
    } else {
      this.local.open.splice(index, 1);
    }
  }
}
