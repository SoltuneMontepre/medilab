import { Component, proxy, signal } from "@odoo/owl";

import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { humanSize } from "@web/core/utils/binary";
import { useService } from "@web/core/utils/hooks";

import { FileChip } from "../file_chip/file_chip";
import { ACCEPTED, isDocument, isImage, uploadLimit } from "../files";

// The images a message holds, as the server checks them too.
const IMAGES_PER_MESSAGE = 4;
const IMAGE_BYTES = 3_750_000;
// The tallest the message box grows, in pixels, before it scrolls.
const INPUT_HEIGHT = 160;

// The message box: the text, its files by button, paste or drop, the mode, today's use and the send button. Images
// show as thumbnails and are read by the assistant; documents show as chips and are only kept to attach to a record.
export class AssistantComposer extends Component {
  static template = "sol_assistant.AssistantComposer";
  static components = { Dropdown, DropdownItem, FileChip };

  fileInput = signal.ref();
  input = signal.ref();

  setup() {
    this.assistant = useService("sol_assistant");
    this.local = proxy({ draft: "", images: [], files: [] });
    this.accepted = ACCEPTED;
    this.keptOnly = _t("Kept to attach to a record: the assistant does not read it.");
    this.modes = [
      { value: "read_only", label: _t("Read only"), icon: "visibility", help: _t("Reads and explains; changes nothing") },
      { value: "ask_first", label: _t("Ask first"), icon: "help", help: _t("Shows every change for you to confirm") },
      { value: "act", label: _t("Act"), icon: "flash_on", help: _t("Makes changes to your own work; asks before others'") },
    ];
  }

  get state() {
    return this.assistant.state;
  }

  // What the message box asks for: what an open question of the last reply asks the person to write.
  get placeholder() {
    const last = this.state.current?.messages?.at(-1);
    const asked = !last?.phase && last?.parts?.findLast((part) => part.question)?.question;
    return (asked?.kind === "value" && asked.placeholder) || _t("Ask the assistant");
  }

  get canSend() {
    return Boolean(this.local.draft.trim() || this.local.images.length || this.local.files.length);
  }

  // The meter of today's use, a still ring filled by the share used: the person's share of their limit, or the
  // laboratory's when that is larger, which its tooltip says. It turns yellow, then red, as the limit comes near.
  get usage() {
    const { person, laboratory } = this.state.usage || {};
    if (person == null && laboratory == null) {
      return null;
    }
    const lab = laboratory != null && laboratory > (person ?? -1);
    const percent = lab ? laboratory : person;
    const title = lab
      ? _t("The laboratory used %s of its daily limit of the assistant.", `${laboratory}%`)
      : _t("You used %s of your daily limit of the assistant.", `${person}%`);
    const tone = percent >= 90 ? "text-danger" : percent >= 70 ? "text-warning" : "text-primary";
    return { percent, title, tone, arc: Math.max(Math.min(percent, 100), 0) };
  }

  get mode() {
    return this.modes.find((mode) => mode.value === (this.state.current?.mode || "read_only"));
  }

  addFiles(files) {
    for (const file of files) {
      if (!isImage(file) && isDocument(file)) {
        this.addDocument(file);
      } else if (!isImage(file)) {
        this.state.error = _t("%s is not an image, a PDF or an office document.", file.name);
      } else if (file.size > IMAGE_BYTES) {
        this.state.error = _t("%(name)s is larger than %(size)s MB.", { name: file.name, size: IMAGE_BYTES / 1_000_000 });
      } else if (this.local.images.length >= IMAGES_PER_MESSAGE) {
        this.state.error = _t("A message holds at most %s images.", IMAGES_PER_MESSAGE);
      } else {
        this.local.images.push({ file, url: URL.createObjectURL(file) });
      }
    }
  }

  addDocument(file) {
    if (file.size > uploadLimit()) {
      this.state.error = _t("%(name)s is larger than %(size)sB.", { name: file.name, size: humanSize(uploadLimit()) });
    } else {
      this.local.files.push({ file, name: file.name, size: file.size, mimetype: file.type });
    }
  }

  onFiles(event) {
    this.addFiles(event.target.files);
    event.target.value = "";
  }

  onPaste(event) {
    const files = [...(event.clipboardData?.files || [])];
    if (files.length) {
      event.preventDefault();
      this.addFiles(files);
    }
  }

  removeImage(image) {
    URL.revokeObjectURL(image.url);
    this.local.images = this.local.images.filter((found) => found !== image);
  }

  removeFile(file) {
    this.local.files = this.local.files.filter((found) => found !== file);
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

  async onMode(mode) {
    await this.assistant.setMode(mode.value);
  }

  async send() {
    const text = this.local.draft.trim();
    if (!this.canSend || this.state.sending) {
      return;
    }
    const { images, files } = this.local;
    this.local.draft = "";
    this.local.images = [];
    this.local.files = [];
    if (this.input()) {
      this.input().style.height = "";
    }
    await this.assistant.send(text, images, [], files);
  }

  onKey(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      this.send();
    }
  }
}
