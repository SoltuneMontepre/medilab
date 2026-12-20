import { router } from "expo-router";
import { useCallback, useRef, useState } from "react";

import {
  ApiError,
  type AssistantAction,
  type AssistantConversation,
  type AssistantConversationDetail,
  type AssistantEvent,
  type AssistantMode,
  type AssistantRecord,
  type AssistantSign,
  type AssistantStarter,
} from "../../api";
import { useT } from "../../locale";
import { useLoad } from "../../load";
import { useAction } from "../../record";
import { useSession } from "../../session";
import { signingPath } from "./records";
import { applied, findAction, findSign, reduce, refusedAtLimit, replayed, type Conversation } from "./reducer";
import { serverTime } from "./times";

// A turn lasts up to 90 seconds on MediLab; the phone waits a little longer for its answer.
const TURN_SECONDS = 120;
// The mode of a new conversation when the person has none before it, as on the web.
const FIRST_MODE: AssistantMode = "ask_first";

const path = (id: number) => `/assistant/conversations/${id}`;

/** A conversation with the assistant, read from MediLab or, for "new", started on the phone and created on MediLab with
 * its first message. Sending shows the person's message and the reply under way at once, then the reply from the
 * turn's events; a send MediLab did not take leaves the conversation as it was, with why. Do it makes a change the
 * same way, with the warnings the person ticked; Wait keeps it for later. A document to sign opens its signing screen,
 * and once the person is back, `signingLeft` reports it and shows how the signing ended. */
export function useAssistant(id: string) {
  const t = useT();
  const { call } = useSession();
  const { problem, run } = useAction();
  const [sending, setSending] = useState(false);
  const [deciding, setDeciding] = useState<number | null>(null);
  // The messages a new conversation offers to send.
  const [starters, setStarters] = useState<AssistantStarter[]>([]);
  // The change whose document's signing screen the person opened, reported once they are back.
  const signing = useRef<number | null>(null);
  const read = useCallback(async (): Promise<Conversation> => {
    if (id === "new") {
      const listed = await call<{ conversations: AssistantConversation[] }>("/assistant/conversations").catch(() => null);
      const mode = listed?.conversations[0]?.mode ?? FIRST_MODE;
      const offered = await call<{ starters: AssistantStarter[] }>("/assistant/starters").catch(() => null);
      setStarters(offered?.starters ?? []);
      return { id: null, title: t("assistant.new"), mode, messages: [], records: {} };
    }
    const detail = await call<AssistantConversationDetail>(path(Number(id)));
    if (!detail) {
      throw new ApiError("not_found", "", 404);
    }
    return replayed(detail, detail.events);
  }, [call, id, t]);
  const { load, setLoad, reload } = useLoad(read);
  const conversation = load.state === "ready" ? load.value : null;
  const setConversation = useCallback((shown: Conversation) => setLoad({ state: "ready", value: shown }), [setLoad]);

  // Runs a turn: shows `before` at once, then the events MediLab answers, which it returns; a turn not run leaves
  // `fallback`. A message refused at once at the daily limit is not kept: its bubble goes and the reply holds the limit.
  const turn = useCallback(
    async (
      before: Conversation,
      fallback: Conversation,
      request: () => Promise<{ events: AssistantEvent[] } | null>,
      decided = false,
    ) => {
      setConversation(before);
      setSending(true);
      try {
        const events = (await request())?.events ?? [];
        const shown = applied(before, events, { decided });
        if (!decided && refusedAtLimit(events)) {
          shown.messages.splice(shown.messages.findLastIndex((message) => message.role === "person"), 1);
        }
        setConversation(shown);
        return events;
      } catch (error) {
        setConversation(fallback);
        throw error;
      } finally {
        setSending(false);
      }
    },
    [setConversation],
  );

  // Whether MediLab kept the message, or refused it at once at the daily limit; null when it was not sent.
  const send = useCallback(
    async (text: string, references: AssistantRecord[], key: string) => {
      let sent: "kept" | "refused" | null = null;
      await run(async () => {
        let current = conversation;
        if (!current) {
          return;
        }
        if (current.id === null) {
          const created = await call<AssistantConversation>("/assistant/conversations", {
            method: "POST",
            body: { mode: current.mode },
          });
          if (!created) {
            return;
          }
          current = { ...current, id: created.id, title: created.title };
        }
        const conversationId = current.id as number;
        const at = serverTime(new Date());
        const before: Conversation = JSON.parse(JSON.stringify(current));
        reduce(before, { type: "person", id: `person-${key}`, text, images: [], records: references, at, action: false });
        reduce(before, { type: "reply", id: `assistant-${key}`, at });
        const events = await turn(before, current, () =>
          call<{ events: AssistantEvent[] }>(`${path(conversationId)}/messages`, {
            method: "POST",
            headers: { "Idempotency-Key": key },
            body: { text, references: references.map((record) => ({ model: record.model, id: record.id })) },
            timeoutSeconds: TURN_SECONDS,
          }),
        );
        sent = refusedAtLimit(events) ? "refused" : "kept";
      });
      return sent;
    },
    [call, conversation, run, turn],
  );

  const decide = useCallback(
    async (actionId: number, verb: "do" | "wait", acknowledged: number[] = [], chosen?: number[]) => {
      await run(async () => {
        const current = conversation;
        if (!current) {
          return;
        }
        setDeciding(actionId);
        try {
          if (verb === "do") {
            await turn(
              current,
              current,
              () =>
                call<{ events: AssistantEvent[] }>(`/assistant/actions/${actionId}/do`, {
                  method: "POST",
                  ...(acknowledged.length || chosen
                    ? { body: { ...(acknowledged.length ? { acknowledged } : {}), ...(chosen ? { chosen } : {}) } }
                    : {}),
                  timeoutSeconds: TURN_SECONDS,
                }),
              true,
            );
            return;
          }
          const waited = await call<AssistantAction>(`/assistant/actions/${actionId}/wait`, { method: "POST" });
          if (waited) {
            const next: Conversation = JSON.parse(JSON.stringify(current));
            const shown = findAction(next, actionId);
            if (shown) {
              Object.assign(shown, waited);
            }
            setConversation(next);
          }
        } finally {
          setDeciding(null);
        }
      });
    },
    [call, conversation, run, setConversation, turn],
  );

  const setMode = useCallback(
    async (mode: AssistantMode) => {
      const current = conversation;
      if (!current) {
        return;
      }
      setConversation({ ...current, mode });
      if (current.id === null) {
        return;
      }
      await run(async () => {
        try {
          const changed = await call<AssistantConversation>(path(current.id as number), { method: "PATCH", body: { mode } });
          if (changed) {
            setConversation({ ...current, mode: changed.mode });
          }
        } catch (error) {
          setConversation(current);
          throw error;
        }
      });
    },
    [call, conversation, run, setConversation],
  );

  const openSigning = useCallback((sign: AssistantSign) => {
    const path = signingPath(sign);
    if (path) {
      signing.current = sign.action_id;
      router.push(path);
    }
  }, []);

  // MediLab reads the document again and says whether the person's signature now stands.
  const signingLeft = useCallback(async () => {
    const actionId = signing.current;
    const current = conversation;
    if (actionId === null || !current) {
      return;
    }
    signing.current = null;
    await run(async () => {
      const ended = await call<AssistantAction>(`/assistant/actions/${actionId}/signed`, { method: "POST" });
      if (ended) {
        const next: Conversation = JSON.parse(JSON.stringify(current));
        const shown = findSign(next, actionId);
        if (shown) {
          shown.state = ended.state;
        }
        setConversation(next);
      }
    });
  }, [call, conversation, run, setConversation]);

  return {
    load,
    reload,
    conversation,
    starters,
    problem,
    sending,
    deciding,
    send,
    decide,
    setMode,
    openSigning,
    signingLeft,
  };
}
