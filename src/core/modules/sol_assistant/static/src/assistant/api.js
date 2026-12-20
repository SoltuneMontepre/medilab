import { rpc } from "@web/core/network/rpc";

// A POST whose response streams events.
async function streamed(url, body) {
  body.append("csrf_token", odoo.csrf_token);
  const response = await fetch(url, { method: "POST", body });
  if (!response.ok) {
    throw new Error(response.statusText);
  }
  return response;
}

// The assistant's routes for the signed-in person's own conversations.
export const assistantApi = {
  usage: () => rpc("/sol_assistant/usage", {}),
  // Ask an administrator for more of today's limit, with a reason; the request and the usage reading.
  requestLimit: (reason) => rpc("/sol_assistant/limit/request", { reason }),
  conversations: (query) => rpc("/sol_assistant/conversations", { query: query || null }),
  read: (conversationId) => rpc("/sol_assistant/conversations/read", { conversation_id: conversationId }),
  create: (mode) => rpc("/sol_assistant/conversations/create", { mode }),
  rename: (conversationId, title) => rpc("/sol_assistant/conversations/rename", { conversation_id: conversationId, title }),
  setMode: (conversationId, mode) => rpc("/sol_assistant/conversations/mode", { conversation_id: conversationId, mode }),
  // Stop the answer being written; the turn ends at its next check and streams its end.
  stop: (conversationId) => rpc("/sol_assistant/conversations/stop", { conversation_id: conversationId }),
  remove: (conversationId) => rpc("/sol_assistant/conversations/delete", { conversation_id: conversationId }),
  waitAction: (actionId) => rpc("/sol_assistant/actions/wait", { action_id: actionId }),
  // The person's own actions in a state, of every conversation, each with its conversation's id and title.
  actions: (state) => rpc("/sol_assistant/actions", { state }),
  cancelAction: (actionId) => rpc("/sol_assistant/actions/cancel", { action_id: actionId }),
  // After the signing dialog closes: the server reads whether the person's signature stands and answers the action.
  signedAction: (actionId) => rpc("/sol_assistant/actions/signed", { action_id: actionId }),
  // The document types the person can tag, and the records of a text typed after @, each as a chip.
  referenceable: () => rpc("/sol_assistant/referenceable", {}),
  records: (query) => rpc("/sol_assistant/records", { query }),
  // The records given as references, each as a chip when the person may read it and its type can be tagged.
  references: (references) => rpc("/sol_assistant/records/references", { references }),
  // The model an action shows, given as its id, XML id or path.
  actionModel: (action) => rpc("/web/action/load", { action_id: action }).then((loaded) => loaded?.res_model || null),

  // Send a message with its images, given as files, the records it names, given as chips, and the documents kept to
  // attach, given as files; the response streams the turn's events.
  send(conversationId, text, images, records = [], documents = []) {
    const body = new FormData();
    body.append("conversation_id", conversationId);
    body.append("text", text);
    body.append("references", JSON.stringify(records.map((record) => ({ model: record.model, id: record.id }))));
    for (const file of images) {
      body.append("images", file, file.name);
    }
    for (const file of documents) {
      body.append("files", file, file.name);
    }
    return streamed("/sol_assistant/conversations/send", body);
  },

  // Make an action with Do it, with the indexes of the warnings the person ticked and, for a plan card, the ids of the
  // changes they kept ticked; the response streams its card, then the turn going on after it.
  doAction(actionId, acknowledged = [], chosen = null) {
    const body = new FormData();
    body.append("action_id", actionId);
    if (acknowledged.length) {
      body.append("acknowledged", JSON.stringify(acknowledged));
    }
    if (chosen) {
      body.append("chosen", JSON.stringify(chosen));
    }
    return streamed("/sol_assistant/actions/do", body);
  },
};
