import { Component, proxy, signal } from "@odoo/owl";

import { browser } from "@web/core/browser/browser";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { humanSize } from "@web/core/utils/binary";
import { usePopover } from "@web/core/popover/popover_hook";
import { useBus, useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";

import { FileChip } from "../file_chip/file_chip";
import { ACCEPTED, isDocument, isImage, uploadLimit } from "../files";
import { AssistantLimit } from "../limit/limit";
import { PAGE_RECORDS } from "../page/page";
import { RecordChip } from "../record_chip/record_chip";
import { recordAddress, recordKey } from "../records";

// The images a message holds, as the server checks them too.
const IMAGES_PER_MESSAGE = 4;
// The documents a message holds, so a change attaching them never shows more.
const DOCUMENTS_PER_MESSAGE = 5;
const IMAGE_BYTES = 3_750_000;
// The tallest the message box grows, in pixels, before it scrolls.
const INPUT_HEIGHT = 160;
// The text typed after @ up to the caret, at the start of the text or after a space.
const MENTION = /(?:^|\s)@([^\s@]{0,40})$/u;
// How long the typing pauses before the records are searched, in milliseconds.
const SEARCH_DELAY = 200;

// The message box: the records it is about as tags, the text, its files by button, paste or drop, the mode, today's use
// and the send button. Images show as thumbnails and are read by the assistant; documents show as chips and are only
// kept to attach to a record. The tags are the records the main screen shows, and those chosen after typing @.
export class AssistantComposer extends Component {
  static template = "sol_assistant.AssistantComposer";
  static components = { Dropdown, DropdownItem, FileChip, RecordChip };

  fileInput = signal.ref();
  input = signal.ref();

  setup() {
    this.assistant = useService("sol_assistant");
    // The records tagged with @, and the open search: the text typed after @, where the @ is, the records found and
    // the one the arrow keys are on.
    this.local = proxy({ draft: "", images: [], files: [], tagged: [], mention: null });
    this.search = useDebounced((query) => this.searchRecords(query), SEARCH_DELAY);
    useBus(this.assistant.bus, "records-changed", () => this.readTags());
    // Its right edge on the meter's, so it keeps off the window's edge beside the send button.
    this.limitPopover = usePopover(AssistantLimit, { position: "top-end" });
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

  // The records the next message carries: the main screen's, then those tagged with @, each once.
  get tags() {
    const tags = [];
    const keys = new Set();
    for (const chip of [...this.assistant.pageTags(), ...this.local.tagged]) {
      if (!keys.has(recordKey(chip)) && tags.length < PAGE_RECORDS) {
        keys.add(recordKey(chip));
        tags.push(chip);
      }
    }
    return tags;
  }

  // Read the records tagged with @ again after a change, such as an order's new status, keeping those tagged meanwhile.
  async readTags() {
    const fresh = new Map((await this.assistant.freshChips(this.local.tagged)).map((chip) => [recordKey(chip), chip]));
    this.local.tagged = this.local.tagged.map((chip) => fresh.get(recordKey(chip)) || chip);
  }

  untag(chip) {
    const key = recordKey(chip);
    if (this.local.tagged.some((found) => recordKey(found) === key)) {
      this.local.tagged = this.local.tagged.filter((found) => recordKey(found) !== key);
    } else {
      this.assistant.removePageTag(chip);
    }
  }

  // Open the search when the text before the caret ends with @ and what follows it, close it otherwise.
  findMention(input) {
    const typed = input.value.slice(0, input.selectionStart).match(MENTION);
    if (!typed) {
      this.local.mention = null;
      return;
    }
    const query = typed[1];
    const start = input.selectionStart - query.length - 1;
    if (this.local.mention?.query === query && this.local.mention.start === start) {
      return;
    }
    this.local.mention = { query, start, results: this.local.mention?.results || [], active: 0, searching: Boolean(query) };
    if (query) {
      this.search(query);
    }
  }

  async searchRecords(query) {
    const results = await this.assistant.searchRecords(query);
    if (this.local.mention?.query === query) {
      Object.assign(this.local.mention, { results, active: 0, searching: false });
    }
  }

  // Tag the record chosen in the search, and take @ and the text after it out of the message.
  pick(chip) {
    const { start, query } = this.local.mention;
    const end = start + query.length + 1;
    this.local.draft = this.local.draft.slice(0, start) + this.local.draft.slice(end);
    if (!this.tags.some((found) => recordKey(found) === recordKey(chip))) {
      this.local.tagged.push(chip);
    }
    this.local.mention = null;
    const input = this.input();
    if (input) {
      input.value = this.local.draft;
      input.focus();
      input.setSelectionRange(start, start);
    }
  }

  // The keys of the search while it shows records: the arrows move, Enter or Tab tags, Escape closes.
  onMentionKey(event) {
    const mention = this.local.mention;
    if (!mention) {
      return false;
    }
    if (event.key === "Escape") {
      this.local.mention = null;
      return true;
    }
    const count = mention.results.length;
    if (!count) {
      return false;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      mention.active = (mention.active + (event.key === "ArrowDown" ? 1 : count - 1)) % count;
      return true;
    }
    if (event.key === "Enter" || event.key === "Tab") {
      this.pick(mention.results[mention.active]);
      return true;
    }
    return false;
  }

  get canSend() {
    return Boolean(this.local.draft.trim() || this.local.images.length || this.local.files.length);
  }

  // The meter of today's use, a still ring filled by the share used: the person's share of their limit, or the
  // laboratory's when that is larger, which its tooltip says. It turns yellow, then red, as the limit comes near. Near
  // the person's limit, or once an administrator decided their request for more, it opens the limit's popover.
  get usage() {
    const { person, laboratory, near, request } = this.state.usage || {};
    if (person == null && laboratory == null) {
      return null;
    }
    const lab = laboratory != null && laboratory > (person ?? -1);
    const percent = lab ? laboratory : person;
    const title = lab
      ? _t("The laboratory used %s of its daily limit of the assistant.", `${laboratory}%`)
      : _t("You used %s of your daily limit of the assistant.", `${person}%`);
    const tone = percent >= 90 ? "text-danger" : percent >= 70 ? "text-warning" : "text-primary";
    const decided = ["granted", "declined"].includes(request?.state) && !this.assistant.seenLimitRequest(request.id);
    return { percent, title, tone, arc: Math.max(Math.min(percent, 100), 0), opens: Boolean(near || decided) };
  }

  toggleLimit(event) {
    if (this.limitPopover.isOpen) {
      this.limitPopover.close();
    } else {
      this.limitPopover.open(event.currentTarget, {});
    }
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
    } else if (this.local.files.length >= DOCUMENTS_PER_MESSAGE) {
      this.state.error = _t("A message holds at most %s documents.", DOCUMENTS_PER_MESSAGE);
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
      return;
    }
    const pasted = (event.clipboardData?.getData("text/plain") || "").trim();
    const address = recordAddress(pasted, browser.location.origin);
    if (address) {
      this.tagAddress(pasted, address);
    }
  }

  // A pasted address stays as text until its record is known; a record the person may tag then becomes a tag and its
  // address leaves the message.
  async tagAddress(pasted, address) {
    const chip = await this.assistant.recordAt(address);
    const at = this.local.draft.indexOf(pasted);
    if (!chip || at < 0) {
      return;
    }
    this.local.draft = this.local.draft.slice(0, at) + this.local.draft.slice(at + pasted.length);
    if (!this.tags.some((found) => recordKey(found) === recordKey(chip))) {
      this.local.tagged.push(chip);
    }
    const input = this.input();
    if (input) {
      input.value = this.local.draft;
      this.fit(input);
      if (document.activeElement === input) {
        input.setSelectionRange(at, at);
      }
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
    this.findMention(event.target);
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
    const { images, files, tagged } = this.local;
    const tags = this.tags;
    this.local.draft = "";
    this.local.images = [];
    this.local.files = [];
    this.local.tagged = [];
    this.local.mention = null;
    if (this.input()) {
      this.input().style.height = "";
    }
    const kept = await this.assistant.send(text, images, tags, files);
    // A message refused at once at a limit comes back to the box, unless the person started another.
    if (kept === false && !this.local.draft && !this.local.images.length && !this.local.files.length) {
      Object.assign(this.local, { draft: text, images, files, tagged });
    }
  }

  onKey(event) {
    if (this.onMentionKey(event)) {
      event.preventDefault();
      return;
    }
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      this.send();
    }
  }
}
