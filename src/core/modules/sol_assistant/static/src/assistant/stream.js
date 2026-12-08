// The events of a streamed response, one JSON object a line, as they arrive. Odoo's module transpiler does not take an
// exported generator function, so it is exported as a constant.
export const streamedEvents = async function* (response) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      pending += decoder.decode(value, { stream: true });
      const lines = pending.split("\n");
      pending = lines.pop();
      for (const line of lines.filter(Boolean)) {
        yield JSON.parse(line);
      }
    }
    if (pending.trim()) {
      yield JSON.parse(pending);
    }
  } finally {
    // A reader left before the response ends, such as at the turn's end event, lets the connection go.
    reader.cancel().catch(() => {});
  }
};
