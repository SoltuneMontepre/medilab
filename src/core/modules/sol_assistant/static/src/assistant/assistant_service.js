import { EventBus, proxy, usePlugin } from "@odoo/owl";
import { BusPlugin } from "@bus/services/bus_plugin";

import { browser } from "@web/core/browser/browser";
import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

import { assistantApi } from "./api";
import { eventChips, freshenChips, recordKey } from "./records";
import { reduce, replay, settle } from "./reducer";
import { streamedEvents } from "./stream";

const { DateTime } = luxon;

// The notification of a new usage reading, sent when an administrator decides the person's request for more.
const USAGE_NOTIFICATION = "sol_assistant.usage";
// The request for more whose decision the person saw, kept in the browser.
const SEEN_REQUEST = "sol_assistant.limit_request_seen";

// The states of a change once it was made or refused, after which the main screen shows it.
const ENDED = ["done", "failed"];

// The card of an action in a conversation, as the panel draws it.
function cardOf(conversation, id) {
  return conversation?.messages
    .flatMap((message) => message.parts || [])
    .find((part) => part.action?.id === id)?.action;
}

// The records a card reports it made or changed, its own and those of each change of a plan card.
function cardRecords(card) {
  return [...(card.records || []), ...(card.actions || []).flatMap((line) => line.records || [])];
}

// The assistant's panel state, shared by the systray button and the panel, so the panel stays open across screens.
export const assistantService = {
  start() {
    const state = proxy({
      open: false,
      available: Boolean(session.assistant?.available),
      administrator: Boolean(session.assistant?.administrator),
      // The messages a new conversation offers to send, which the administrator lists.
      starters: session.assistant?.starters || [],
      conversations: [],
      // The changes of every conversation left waiting, which the history lists above the conversations.
      waiting: [],
      query: "",
      current: null,
      showHistory: false,
      sending: false,
      // The person stopped the answer being written, which ends once the turn streams its end.
      stopping: false,
      // The conversation or the history is being read; the panel shows placeholders meanwhile.
      loading: false,
      loadingHistory: false,
      error: "",
      usage: null,
      // The request for more whose decision the person saw, so the meter stops opening for it.
      seenRequest: browser.localStorage.getItem(SEEN_REQUEST) || "",
      // What the main screen shows, as its document type and record ids, the chips of those the person can tag, and
      // those they took off, which stay off until the screen shows other records.
      page: null,
      pageTags: [],
      pageRemoved: [],
      // The replies' timelines the person opened or closed, by reply id, kept while the page is open.
      timelines: {},
      // The changes of each open plan card the person unticked, by card id, which its Do it leaves out.
      leftOut: {},
    });
    // The component that last told what the main screen shows, and the types the person can tag, read once.
    let pageOwner = null;
    let referenceable = null;
    // The main screen's views the panel reloads after a change, and the cards that say the open form has changes the
    // person has not saved.
    const views = new Set();
    let unsavedCards = [];
    // Tells the message box that records changed, so it reads its tags again.
    const bus = new EventBus();
    // A decision on the person's request for more fills the meter again without a reload.
    const busPlugin = usePlugin(BusPlugin);
    busPlugin.subscribe(USAGE_NOTIFICATION, (usage) => {
      state.usage = usage;
    });
    busPlugin.start();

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
      clearUnsaved();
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

    function addView(view) {
      views.add(view);
    }

    function removeView(view) {
      views.delete(view);
    }

    function clearUnsaved() {
      for (const card of unsavedCards) {
        card.unsavedPage = false;
      }
      unsavedCards = [];
    }

    // The chips as they read now, such as a record's new status; a chip that cannot be read stays as it was.
    async function freshChips(chips) {
      if (!chips.length) {
        return chips;
      }
      let read = [];
      try {
        read = await assistantApi.references(chips.map(({ model, id }) => ({ model, id })));
      } catch {
        return chips;
      }
      const byKey = new Map(read.map((chip) => [recordKey(chip), chip]));
      return chips.map((chip) => byKey.get(recordKey(chip)) || chip);
    }

    // Gives the chips of the open conversation and the page's tags the status their records have now, as read again.
    async function refreshChips(chips) {
      const fresh = eventChips({ records: await freshChips(chips) });
      if (state.current) {
        freshenChips([state.current.records, state.current.messages.filter((message) => message.role !== "person")], fresh);
      }
      freshenChips(state.pageTags, fresh);
    }

    // After changes were made or refused, show their records as they are now, once for all of them. Once one was made,
    // the open form reloads whatever record it shows, since a change to one record changes others, such as a payment
    // an order's balance; when it has changes the person has not saved, the cards of its record or document type say
    // so. A list, kanban or calendar of their document type reloads, which shows a record made too; and the message
    // box's tags read again. A message already sent keeps its tags as they were.
    async function showChanges(cards) {
      const records = cards.flatMap(cardRecords);
      const made = cards.some((card) => card.state === "done" || card.actions?.some((line) => line.state === "done"));
      if (!records.length && !made) {
        return;
      }
      const keys = new Set(records.map(recordKey));
      const models = new Set(records.map((record) => record.model));
      for (const view of [...views]) {
        try {
          if (view.load) {
            if (models.has(view.model)) {
              await view.load();
            }
            continue;
          }
          const root = view.form();
          if (!root || root.isNew) {
            continue;
          }
          const key = recordKey({ model: view.model, id: root.resId });
          if (!made && !keys.has(key)) {
            continue;
          }
          if (await root.isDirty()) {
            const concerned = cards.filter((card) =>
              cardRecords(card).some((record) => recordKey(record) === key || record.model === view.model)
            );
            for (const card of concerned) {
              card.unsavedPage = true;
              unsavedCards.push(card);
            }
          } else {
            await root.load();
          }
        } catch {
          // A view that cannot reload keeps what it shows; the person reloads it.
        }
      }
      const page = state.page;
      const tags = await freshChips(state.pageTags);
      if (pageKey(page) === pageKey(state.page)) {
        state.pageTags = tags;
      }
      bus.trigger("records-changed");
    }

    // Reload the open form the person kept unsaved changes on, dropping those changes, once they chose Reload on a card.
    async function reloadPage() {
      for (const view of [...views].filter((found) => found.form)) {
        const root = view.form();
        if (root && !root.isNew) {
          await root.discard();
          await root.load();
        }
      }
      clearUnsaved();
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

    // Ask an administrator for more of today's limit; the meter and every limit block then say it waits.
    async function requestMore(reason) {
      const answer = await assistantApi.requestLimit(reason);
      state.usage = answer.usage;
      return answer.request;
    }

    function seenLimitRequest(id) {
      return Boolean(id) && state.seenRequest === String(id);
    }

    function seeLimitRequest(id) {
      state.seenRequest = String(id);
      browser.localStorage.setItem(SEEN_REQUEST, state.seenRequest);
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
      await decide(cardOf(state.current, item.id) || item, "do");
    }

    // Cancel a waiting change from the history; its card in an open conversation shows it cancelled.
    async function cancelWaiting(item) {
      const cancelled = await assistantApi.cancelAction(item.id);
      state.waiting = state.waiting.filter((found) => found.id !== item.id);
      const card = cardOf(state.current, item.id);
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

    // The panel docks under the top bar, whose height the theme sets: it follows the bar while open. Closing it gives
    // the focus back to where it was when it opened.
    let navbarObserver = null;
    let focusedBefore = null;

    function dock(open) {
      document.body.classList.toggle("o_assistant_open", open);
      navbarObserver?.disconnect();
      navbarObserver = null;
      const navbar = document.querySelector(".o_navbar");
      if (open && navbar) {
        navbarObserver = new ResizeObserver(() =>
          document.body.style.setProperty("--o-assistant-top", `${navbar.getBoundingClientRect().bottom}px`)
        );
        navbarObserver.observe(navbar);
      }
      if (open) {
        focusedBefore = document.activeElement;
      } else {
        const back = focusedBefore?.isConnected ? focusedBefore : document.querySelector(".o_assistant_systray");
        focusedBefore = null;
        back?.focus({ preventScroll: true });
      }
    }

    async function toggle() {
      state.open = !state.open;
      dock(state.open);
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
      const person = conversation.messages.at(-1);
      reduce(conversation, { type: "reply", id: `assistant-${sentAt}`, at });
      const first = await streamInto(conversation, () =>
        assistantApi.send(
          conversation.id,
          text,
          images.map((image) => image.file),
          records,
          files.map((file) => file.file)
        )
      );
      // A message refused at once at a limit is not kept: its bubble goes, the message box gets it back, and the
      // reply holds the limit's block.
      if (first === "limit") {
        conversation.messages.splice(conversation.messages.indexOf(person), 1);
        return false;
      }
      return true;
    }

    // Reduce the events a request streams into the conversation, while the panel shows it is sending. Sending ends at
    // the turn's end event, or when the response ends without one, such as after a Do it that does not go on. The
    // changes made or refused show on the main screen once the request ends, or once the turn goes on after Do it. The
    // card a Do it sends before the reply that goes on is marked as decided, so it changes where it is.
    async function streamInto(conversation, request, { decided = false } = {}) {
      let replied = !decided;
      state.sending = true;
      state.error = "";
      let ended = [];
      let first = null;
      const showEnded = () => {
        if (ended.length) {
          showChanges(ended);
          ended = [];
        }
      };
      try {
        for await (const event of streamedEvents(await request())) {
          first ||= event.type;
          if (event.type === "done") {
            state.usage = event.usage;
            break;
          }
          if (event.type === "person") {
            showEnded();
          }
          replied ||= event.type === "reply";
          reduce(conversation, event.type === "action" && !replied ? { ...event, decided: true } : event);
          // The page's tags show their records as the event brings them too.
          freshenChips(state.pageTags, eventChips(event));
          if (event.type === "action" && ENDED.includes(event.action.state)) {
            const card = cardOf(conversation, event.action.id);
            if (card && !ended.includes(card)) {
              ended.push(card);
            }
          }
        }
      } catch {
        reduce(conversation, {
          type: "error",
          message: _t("The model is unavailable: the assistant could not be reached. Try again."),
        });
      } finally {
        state.sending = false;
        state.stopping = false;
        settle(conversation);
        showEnded();
      }
      return first;
    }

    // Stop the answer being written. The turn drops what it has not shown and ends, which ends sending.
    async function stop() {
      const conversation = state.current;
      if (!state.sending || state.stopping || !conversation?.id) {
        return;
      }
      state.stopping = true;
      await assistantApi.stop(conversation.id);
    }

    // Make the action with Do it, with the warnings the person ticked and, on a plan card, only the changes they kept
    // ticked, after which the card settles and the assistant goes on with the turn; or keep it waiting with Wait.
    async function decide(action, verb, acknowledged = []) {
      if (verb === "do") {
        const chosen = chosenOf(action);
        await streamInto(state.current, () => assistantApi.doAction(action.id, acknowledged, chosen), {
          decided: true,
        });
      } else {
        Object.assign(action, await assistantApi.waitAction(action.id));
      }
    }

    // The ids of the changes of a plan card the person kept ticked; null for a card of one change.
    function chosenOf(card) {
      if (!card.actions?.length) {
        return null;
      }
      const left = state.leftOut[card.id] || [];
      return card.actions.map((line) => line.id).filter((id) => !left.includes(id));
    }

    return {
      state,
      bus,
      addView,
      removeView,
      freshChips,
      refreshChips,
      showChanges,
      reloadPage,
      loadUsage,
      requestMore,
      seenLimitRequest,
      seeLimitRequest,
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
      stop,
      decide,
      chosenOf,
    };
  },
};

registry.category("services").add("sol_assistant", assistantService);
