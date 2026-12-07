import { Component, proxy, signal, useEffect } from "@odoo/owl";

import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

import { WORKING_MODES } from "./assistant_service";
import { renderMarkdown } from "./markdown";

// The images a message holds, as the server checks them too.
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
const IMAGES_PER_MESSAGE = 4;
const IMAGE_BYTES = 3_750_000;
// The tallest the message box grows, in pixels, before it scrolls.
const INPUT_HEIGHT = 160;

// The assistant beside the current screen: the conversation, the mode, a new conversation and the history.
export class AssistantPanel extends Component {
  static template = "sol_assistant.AssistantPanel";

  messagesEnd = signal.ref();
  fileInput = signal.ref();
  input = signal.ref();

  setup() {
    this.assistant = useService("sol_assistant");
    this.dialog = useService("dialog");
    this.local = proxy({ draft: "", images: [], renaming: null, title: "" });
    this.modes = [
      { value: "read_only", label: _t("Read only") },
      { value: "ask_first", label: _t("Ask first") },
      { value: "act", label: _t("Act") },
    ];
    useEffect(() => {
      const messages = this.state.current?.messages;
      const last = messages?.at(-1)?.text;
      if (last !== undefined || messages) {
        this.messagesEnd()?.scrollIntoView({ block: "end" });
      }
    });
  }

  get state() {
    return this.assistant.state;
  }

  get canSend() {
    return Boolean(this.local.draft.trim() || this.local.images.length);
  }

  // The ring of today's use: the person's share of their limit, or the laboratory's when that is larger.
  get usage() {
    const { person, laboratory } = this.state.usage || {};
    if (person == null && laboratory == null) {
      return null;
    }
    if (laboratory != null && laboratory > (person ?? -1)) {
      return { percent: laboratory, title: _t("The laboratory used %s of its daily limit of the assistant.", `${laboratory}%`) };
    }
    return { percent: person, title: _t("You used %s of your daily limit of the assistant.", `${person}%`) };
  }

  // What a step does, in words, by its operation's area; the operation's name otherwise.
  stepLabel(step) {
    const area = step.name.split(".")[0];
    const labels = {
      task: _t("Reading your tasks"),
      today: _t("Reading your day"),
    };
    return labels[area] || step.name;
  }

  markdown(text) {
    return renderMarkdown(text);
  }

  isLater(mode) {
    return !WORKING_MODES.includes(mode.value);
  }

  async showHistory() {
    this.state.showHistory = !this.state.showHistory;
    if (this.state.showHistory) {
      await this.assistant.loadConversations();
    }
  }

  async search(event) {
    this.state.query = event.target.value;
    await this.assistant.loadConversations();
  }

  startRename(conversation) {
    this.local.renaming = conversation.id;
    this.local.title = conversation.title;
  }

  async rename(conversation) {
    await this.assistant.rename(conversation, this.local.title);
    this.local.renaming = null;
  }

  onRenameKey(event, conversation) {
    if (event.key === "Enter") {
      this.rename(conversation);
    } else if (event.key === "Escape") {
      this.local.renaming = null;
    }
  }

  remove(conversation) {
    this.dialog.add(ConfirmationDialog, {
      body: _t("Delete the conversation “%s”? It cannot be brought back.", conversation.title),
      confirmLabel: _t("Delete"),
      confirm: () => this.assistant.remove(conversation),
      cancel: () => {},
    });
  }

  addImages(files) {
    for (const file of files) {
      if (!IMAGE_TYPES.includes(file.type)) {
        this.state.error = _t("%s is not a PNG, JPEG, GIF or WebP image.", file.name);
      } else if (file.size > IMAGE_BYTES) {
        this.state.error = _t("%(name)s is larger than %(size)s MB.", { name: file.name, size: IMAGE_BYTES / 1_000_000 });
      } else if (this.local.images.length >= IMAGES_PER_MESSAGE) {
        this.state.error = _t("A message holds at most %s images.", IMAGES_PER_MESSAGE);
      } else {
        this.local.images.push({ file, url: URL.createObjectURL(file) });
      }
    }
  }

  onFiles(event) {
    this.addImages(event.target.files);
    event.target.value = "";
  }

  onPaste(event) {
    const files = [...(event.clipboardData?.files || [])];
    if (files.length) {
      event.preventDefault();
      this.addImages(files);
    }
  }

  removeImage(image) {
    URL.revokeObjectURL(image.url);
    this.local.images = this.local.images.filter((found) => found !== image);
  }

  onInput(event) {
    this.local.draft = event.target.value;
    this.fit(event.target);
  }

  // The message box grows with its text, up to a few lines.
  fit(input) {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, INPUT_HEIGHT)}px`;
  }

  async onMode(event) {
    await this.assistant.setMode(event.target.value);
    event.target.value = this.state.current?.mode || "read_only";
  }

  async send() {
    const text = this.local.draft.trim();
    if (!this.canSend || this.state.sending) {
      return;
    }
    const images = this.local.images;
    this.local.draft = "";
    this.local.images = [];
    if (this.input()) {
      this.input().style.height = "";
    }
    await this.assistant.send(text, images);
  }

  onKey(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      this.send();
    }
  }
}

registry.category("main_components").add("sol_assistant.panel", { Component: AssistantPanel });
