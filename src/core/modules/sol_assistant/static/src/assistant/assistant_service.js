import { proxy } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

// The modes the assistant works in so far; the others are shown and say they come later.
export const WORKING_MODES = ["read_only"];

// The assistant's panel state, shared by the systray button and the panel, so the panel stays open across screens.
export const assistantService = {
  start() {
    const state = proxy({
      open: false,
      available: Boolean(session.assistant?.available),
      administrator: Boolean(session.assistant?.administrator),
      conversations: [],
      query: "",
      current: null,
      showHistory: false,
      sending: false,
      // The conversation or the history is being read; the panel shows placeholders meanwhile.
      loading: false,
      loadingHistory: false,
      error: "",
      usage: null,
    });

    async function loadUsage() {
      state.usage = await rpc("/sol_assistant/usage", {});
    }

    async function loadConversations() {
      state.loadingHistory = true;
      try {
        state.conversations = await rpc("/sol_assistant/conversations", { query: state.query || null });
      } finally {
        state.loadingHistory = false;
      }
    }

    async function open(conversationId) {
      state.showHistory = false;
      state.error = "";
      state.loading = true;
      try {
        state.current = await rpc("/sol_assistant/conversations/read", { conversation_id: conversationId });
      } finally {
        state.loading = false;
      }
    }

    // A new conversation is kept only once its first message is sent, so the history holds no empty ones.
    function start() {
      state.current = { id: null, title: _t("New conversation"), mode: "read_only", messages: [] };
      state.showHistory = false;
      state.error = "";
    }

    async function toggle() {
      state.open = !state.open;
      document.body.classList.toggle("o_assistant_open", state.open);
      if (state.open && state.available) {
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
      const renamed = await rpc("/sol_assistant/conversations/rename", { conversation_id: conversation.id, title });
      Object.assign(conversation, renamed);
      if (state.current?.id === conversation.id) {
        state.current.title = renamed.title;
      }
    }

    async function remove(conversation) {
      await rpc("/sol_assistant/conversations/delete", { conversation_id: conversation.id });
      state.conversations = state.conversations.filter((found) => found.id !== conversation.id);
      if (state.current?.id === conversation.id) {
        state.current = null;
      }
    }

    async function setMode(mode) {
      if (!WORKING_MODES.includes(mode)) {
        state.error = _t("This mode comes in a later version of the assistant. It works in Read only for now.");
        return;
      }
      state.error = "";
      if (!state.current?.id) {
        return;
      }
      const changed = await rpc("/sol_assistant/conversations/mode", { conversation_id: state.current.id, mode });
      state.current.mode = changed.mode;
    }

    // Send the person's text and images, given as { file, url }, and stream the assistant's answer into the panel.
    async function send(text, images = []) {
      if (!state.current) {
        start();
      }
      const conversation = state.current;
      if (!conversation.id) {
        Object.assign(conversation, await rpc("/sol_assistant/conversations/create", {}));
      }
      conversation.messages.push({
        id: `person-${Date.now()}`,
        role: "person",
        text,
        images: images.map((image) => ({ url: image.url, name: image.file.name })),
      });
      // The reply's plan is the checklist the assistant keeps for a request of several steps; its parts are its texts
      // and its lists of steps, in order. phase: thinking until words or a step come,
      // reading while a step runs, then writing.
      const answer = { id: `assistant-${Date.now()}`, role: "assistant", plan: [], parts: [], phase: "thinking", error: "" };
      conversation.messages.push(answer);
      const shown = conversation.messages.at(-1);
      state.sending = true;
      state.error = "";
      try {
        const body = new FormData();
        body.append("conversation_id", conversation.id);
        body.append("text", text);
        for (const image of images) {
          body.append("images", image.file, image.file.name);
        }
        body.append("csrf_token", odoo.csrf_token);
        const response = await fetch("/sol_assistant/conversations/send", { method: "POST", body });
        if (!response.ok) {
          throw new Error(response.statusText);
        }
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let pending = "";
        for (;;) {
          const { done, value } = await reader.read();
          if (done) {
            break;
          }
          pending += decoder.decode(value, { stream: true });
          const lines = pending.split("\n");
          pending = lines.pop();
          for (const line of lines.filter(Boolean)) {
            const event = JSON.parse(line);
            if (event.type === "text") {
              // The words of a later round, after a step, start a new part.
              const last = shown.parts.at(-1);
              if (shown.phase === "writing" && last?.text !== undefined) {
                last.text += event.text;
              } else {
                shown.parts.push({ text: event.text });
              }
              shown.phase = "writing";
            } else if (event.type === "operation" && event.state === "running") {
              const last = shown.parts.at(-1);
              if (last?.steps) {
                last.steps.push({ name: event.name, state: "running" });
              } else {
                shown.parts.push({ steps: [{ name: event.name, state: "running" }] });
              }
              shown.phase = "reading";
            } else if (event.type === "operation") {
              const step = shown.parts
                .flatMap((part) => part.steps || [])
                .findLast((found) => found.name === event.name && found.state === "running");
              if (step) {
                step.state = event.state;
              }
              shown.phase = "thinking";
            } else if (event.type === "plan") {
              shown.plan = event.steps;
              shown.phase = "thinking";
            } else if (event.type === "error") {
              shown.error = event.message;
            } else if (event.type === "done") {
              state.usage = event.usage;
            }
          }
        }
      } catch {
        shown.error = _t("The model is unavailable: the assistant could not be reached. Try again.");
      } finally {
        state.sending = false;
        shown.phase = null;
        if (!shown.parts.length && !shown.plan.length && !shown.error) {
          conversation.messages.splice(conversation.messages.indexOf(shown), 1);
        }
        const fresh = await rpc("/sol_assistant/conversations/read", { conversation_id: conversation.id });
        if (state.current?.id === conversation.id) {
          state.current.title = fresh.title;
        }
      }
    }

    return { state, loadUsage, loadConversations, open, start, toggle, rename, remove, setMode, send };
  },
};

registry.category("services").add("sol_assistant", assistantService);
