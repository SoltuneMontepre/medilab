import { rpc } from "@web/core/network/rpc";

// The assistant's routes for the signed-in person's own conversations.
export const assistantApi = {
  usage: () => rpc("/sol_assistant/usage", {}),
  conversations: (query) => rpc("/sol_assistant/conversations", { query: query || null }),
  read: (conversationId) => rpc("/sol_assistant/conversations/read", { conversation_id: conversationId }),
  create: (mode) => rpc("/sol_assistant/conversations/create", { mode }),
  rename: (conversationId, title) => rpc("/sol_assistant/conversations/rename", { conversation_id: conversationId, title }),
  setMode: (conversationId, mode) => rpc("/sol_assistant/conversations/mode", { conversation_id: conversationId, mode }),
  remove: (conversationId) => rpc("/sol_assistant/conversations/delete", { conversation_id: conversationId }),
  doAction: (actionId) => rpc("/sol_assistant/actions/do", { action_id: actionId }),
  waitAction: (actionId) => rpc("/sol_assistant/actions/wait", { action_id: actionId }),

  // Send a message with its images, given as files; the response streams the turn's events.
  async send(conversationId, text, files) {
    const body = new FormData();
    body.append("conversation_id", conversationId);
    body.append("text", text);
    for (const file of files) {
      body.append("images", file, file.name);
    }
    body.append("csrf_token", odoo.csrf_token);
    const response = await fetch("/sol_assistant/conversations/send", { method: "POST", body });
    if (!response.ok) {
      throw new Error(response.statusText);
    }
    return response;
  },
};
