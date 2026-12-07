import { proxy } from "@odoo/owl";

import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

import { assistantApi } from "./api";
import { recordKey } from "./records";
import { reduce, replay, settle } from "./reducer";
import { streamedEvents } from "./stream";

const { DateTime } = luxon;

// The assistant's panel state, shared by the systray button and the panel, so the panel stays open across screens.
export const assistantService = {
  start() {
    const state = proxy({
      open: false,
      available: Boolean(session.assistant?.available),
      administrator: Boolean(session.assistant?.administrator),
      conversations: [],
      // The changes of every conversation left waiting, which the history lists above the conversations.
      waiting: [],
      query: "",
      current: null,
      showHistory: false,
      sending: false,
      // The conversation or the history is being read; the panel shows placeholders meanwhile.
      loading: false,
      loadingHistory: false,
      error: "",
      usage: null,
      // What the main screen shows, as its document type and record ids, the chips of those the person can tag, and
      // those they took off, which stay off until the screen shows other records.
      page: null,
      pageTags: [],
      pageRemoved: [],
      // The replies' timelines the person opened or closed, by reply id, kept while the page is open.
      timelines: {},
    });
    // The component that last told what the main screen shows, and the types the person can tag, read once.
    let pageOwner = null;
    let referenceable = null;

    function pageKey(page) {
      return page ? `${page.model}:${page.ids.join(",")}` : "";
    }

    async function canTag(model) {
      referenceable ||= assistantApi.referenceable().then(
        (types) => new Set(types.map((type) => type.model)),
        () => {
          referenceable = null;
          return new Set();
        }
      );
      return (await referenceable).has(model);
    }

    // The main screen shows other records: the tag follows them, and a tag taken off comes back.
    function showPage(owner, page) {
      if (!page && owner !== pageOwner) {
        return;
      }
      pageOwner = page ? owner : null;
      if (pageKey(page) === pageKey(state.page)) {
        return;
      }
      state.page = page;
      state.pageTags = [];
      state.pageRemoved = [];
      if (state.open) {
        loadPageTags();
      }
    }

    async function loadPageTags() {
      const page = state.page;
      if (!state.available || !page?.ids.length || !(await canTag(page.model))) {
        return;
      }
      let chips = [];
      try {
        chips = await assistantApi.references(page.ids.map((id) => ({ model: page.model, id })));
      } catch {
        chips = [];
      }
      if (pageKey(page) === pageKey(state.page)) {
        state.pageTags = chips;
      }
    }

    // The page's tags the next message carries.
    function pageTags() {
      return state.pageTags.filter((chip) => !state.pageRemoved.includes(recordKey(chip)));
    }

    function removePageTag(chip) {
      state.pageRemoved.push(recordKey(chip));
    }

    // The records of a text typed after @; none when they cannot be read.
    async function searchRecords(query) {
      try {
        return await assistantApi.records(query);
      } catch {
        return [];
      }
    }

    // The record a pasted address opens, as a chip when the person may tag it; null otherwise.
    async function recordAt(address) {
      try {
        const model = address.model || (await assistantApi.actionModel(address.action));
        if (!model || !(await canTag(model))) {
          return null;
        }
        const [chip] = await assistantApi.references([{ model, id: address.id }]);
        return chip || null;
      } catch {
        return null;
      }
    }

    async function loadUsage() {
      state.usage = await assistantApi.usage();
    }

    async function loadConversations() {
      state.loadingHistory = true;
      try {
        state.conversations = await assistantApi.conversations(state.query);
      } finally {
        state.loadingHistory = false;
      }
    }

    async function loadWaiting() {
      state.waiting = await assistantApi.actions("waiting");
    }

    // Make a waiting change from the history: its conversation opens, and its card there is made with Do it. One with
    // warnings to tick only opens, so the person ticks them on its card.
    async function doWaiting(item) {
      await open(item.conversation_id);
      if ((item.summary?.warnings || []).some((warning) => warning.acknowledge)) {
        return;
      }
      const card = state.current.messages
        .flatMap((message) => message.parts || [])
        .find((part) => part.action?.id === item.id)?.action;
      await decide(card || item, "do");
    }

    // Cancel a waiting change from the history; its card in an open conversation shows it cancelled.
    async function cancelWaiting(item) {
      const cancelled = await assistantApi.cancelAction(item.id);
      state.waiting = state.waiting.filter((found) => found.id !== item.id);
      const card = state.current?.messages
        .flatMap((message) => message.parts || [])
        .find((part) => part.action?.id === item.id)?.action;
      if (card) {
        Object.assign(card, cancelled);
      }
    }

    async function open(conversationId) {
      state.showHistory = false;
      state.error = "";
      state.loading = true;
      try {
        const { events, ...conversation } = await assistantApi.read(conversationId);
        state.current = replay(conversation, events);
      } finally {
        state.loading = false;
      }
    }

    // A new conversation is kept only once its first message is sent, so the history holds no empty ones.
    // A new conversation starts in the mode of the person's last one, Ask first for their first.
    function start() {
      const mode = state.current?.mode || state.conversations[0]?.mode || "ask_first";
      state.current = { id: null, title: _t("New conversation"), mode, messages: [], records: {} };
      state.showHistory = false;
      state.error = "";
    }

    async function toggle() {
      state.open = !state.open;
      document.body.classList.toggle("o_assistant_open", state.open);
      if (state.open && state.available) {
        loadPageTags();
        await loadUsage();
      }
      if (state.open && state.available && !state.current) {
        await loadConversations();
        if (state.conversations.length) {
          await open(state.conversations[0].id);
        }
      }
    }

    async function rename(conversation, title) {
      const renamed = await assistantApi.rename(conversation.id, title);
      Object.assign(conversation, renamed);
      if (state.current?.id === conversation.id) {
        state.current.title = renamed.title;
      }
    }

    async function remove(conversation) {
      await assistantApi.remove(conversation.id);
      state.conversations = state.conversations.filter((found) => found.id !== conversation.id);
      if (state.current?.id === conversation.id) {
        state.current = null;
      }
    }

    async function setMode(mode) {
      state.error = "";
      if (!state.current) {
        start();
      }
      state.current.mode = mode;
      if (!state.current.id) {
        return;
      }
      const changed = await assistantApi.setMode(state.current.id, mode);
      state.current.mode = changed.mode;
    }

    // Send the person's text and images, given as { file, url }, with the records it names, given as chips, such as
    // a suggestion they chose, and the documents kept to attach, given as { file, name, size, mimetype }, and stream
    // the assistant's answer into the panel. Nothing is sent while a reply streams.
    async function send(text, images = [], records = [], files = []) {
      if (state.sending) {
        return;
      }
      if (!state.current) {
        start();
      }
      const conversation = state.current;
      if (!conversation.id) {
        Object.assign(conversation, await assistantApi.create(conversation.mode));
      }
      const sentAt = Date.now();
      const at = serializeDateTime(DateTime.now());
      reduce(conversation, {
        type: "person",
        id: `person-${sentAt}`,
        text,
        images: images.map((image) => ({ url: image.url, name: image.file.name })),
        files: files.map(({ name, size, mimetype }) => ({ name, size, mimetype })),
        records,
        at,
      });
      reduce(conversation, { type: "reply", id: `assistant-${sentAt}`, at });
      await streamInto(conversation, () =>
        assistantApi.send(
          conversation.id,
          text,
          images.map((image) => image.file),
          records,
          files.map((file) => file.file)
        )
      );
    }

    // Reduce the events a request streams into the conversation, while the panel shows it is sending.
    async function streamInto(conversation, request) {
      state.sending = true;
      state.error = "";
      try {
        for await (const event of streamedEvents(await request())) {
          if (event.type === "done") {
            state.usage = event.usage;
          } else {
            reduce(conversation, event);
          }
        }
      } catch {
        reduce(conversation, {
          type: "error",
          message: _t("The model is unavailable: the assistant could not be reached. Try again."),
        });
      } finally {
        state.sending = false;
        settle(conversation);
      }
    }

    // Make an action with Do it, after which the card settles and the assistant goes on with the turn, or keep it for
    // later with Wait.
    // Make the action with Do it, with the warnings the person ticked, or keep it waiting.
    async function decide(action, verb, acknowledged = []) {
      if (verb === "do") {
        await streamInto(state.current, () => assistantApi.doAction(action.id, acknowledged));
      } else {
        Object.assign(action, await assistantApi.waitAction(action.id));
      }
    }

    return {
      state,
      loadUsage,
      loadConversations,
      loadWaiting,
      doWaiting,
      cancelWaiting,
      showPage,
      pageTags,
      removePageTag,
      searchRecords,
      recordAt,
      open,
      start,
      toggle,
      rename,
      remove,
      setMode,
      send,
      decide,
    };
  },
};

registry.category("services").add("sol_assistant", assistantService);
