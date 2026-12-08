import { router } from "expo-router";

import { useT } from "../../locale";
import { ASSISTANT_MODULE, usePersonRead } from "../../person";
import { NavButton } from "../shared/Navbar";

/** The navbar's way to ask the assistant about the document on screen, shown when the assistant is installed: a new
 * conversation whose first message names the document. */
export function AskAssistant({ document }: Readonly<{ document: { model: string; id: number; name: string } }>) {
  const t = useT();
  const person = usePersonRead();
  if (!person?.modules.includes(ASSISTANT_MODULE)) {
    return null;
  }
  return (
    <NavButton
      testID="ask-assistant"
      icon="robot-outline"
      label={t("assistant.ask")}
      onPress={() =>
        router.push({
          pathname: "/assistant/[id]",
          params: { id: "new", model: document.model, record: String(document.id), name: document.name },
        })
      }
    />
  );
}
