import { randomUUID } from "expo-crypto";
import { useFocusEffect, useLocalSearchParams } from "expo-router";
import { useCallback, useEffect, useRef, useState, type ComponentRef } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import type { AssistantMode, AssistantRecord } from "../../api";
import type { Load } from "../../load";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, fontSize, layout, radius, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { LoadNotice } from "../connection/LoadNotice";
import { EmptyState } from "../shared/EmptyState";
import { Icon } from "../shared/Icon";
import { Pills } from "../shared/Pills";
import { content, Screen } from "../shared/Screen";
import { cardRecords, showsAnything } from "./blocks";
import { RecordChip } from "./RecordChip";
import { recordIcon } from "./records";
import type { Conversation, PersonMessage, Reply } from "./reducer";
import { ReplyView } from "./ReplyView";
import { useAssistant } from "./useAssistant";

const MODES: AssistantMode[] = ["read_only", "ask_first", "act"];
// The records a message carries at most, as on the web.
const TAGS_PER_MESSAGE = 20;
// The text typed after @ up to the caret, at the start of the text or after a space.
const MENTION = /(?:^|\s)@([^\s@]{0,40})$/u;
// How long the typing pauses before the records are searched, in milliseconds.
const SEARCH_DELAY = 200;

const keyOf = (record: { model: string; id: number }) => `${record.model}:${record.id}`;

/** The document the assistant was opened from, which the next message names. */
function attachedOf(params: { model?: string; record?: string; name?: string }): AssistantRecord | null {
  const id = Number(params.record);
  if (!params.model || !Number.isInteger(id) || id <= 0) {
    return null;
  }
  const name = params.name ?? "";
  return { model: params.model, id, type: "", icon: "", code: name, name, status: "" };
}

// The person's message after a reply, which answers its question.
function answerOf(messages: Conversation["messages"], index: number): PersonMessage | null {
  return messages.slice(index + 1).find((message): message is PersonMessage => message.role === "person") ?? null;
}

// The records the cards of the reply before showed, when this reply goes on after the person's Do it there.
function shownBefore(messages: Conversation["messages"], index: number): AssistantRecord[] {
  const person = messages[index - 1];
  if (person?.role !== "person" || !person.action) {
    return [];
  }
  const before = messages.slice(0, index - 1).findLast((message): message is Reply => message.role === "assistant");
  return before ? cardRecords(before) : [];
}

// The open search of records: the text typed after @ and where the @ is.
function mentionOf(text: string, caret: number | null): { query: string; start: number } | null {
  const before = text.slice(0, caret ?? text.length);
  const typed = MENTION.exec(before);
  return typed ? { query: typed[1], start: before.length - typed[1].length - 1 } : null;
}

/** A conversation with the assistant, as the web's panel: the person's messages and the assistant's replies, its mode
 * and the message box. The person's message of a Do it is left out, as its card shows it, and so is a reply that shows
 * nothing. The records the next message is about show as tags: the document the screen was opened from, and those the
 * person chose after typing @. Back from a document's signing screen, the assistant is told how the signing ended. */
export function AssistantScreen() {
  const t = useT();
  const params = useLocalSearchParams<{ id: string; model?: string; record?: string; name?: string }>();
  const assistant = useAssistant(params.id);
  const { conversation, load, sending, signingLeft } = assistant;
  const [tags, setTags] = useState<AssistantRecord[]>(() => {
    const attached = attachedOf(params);
    return attached ? [attached] : [];
  });
  const [text, setText] = useState("");
  // Where the caret is in the message box, or null at the end of its text.
  const [caret, setCaret] = useState<number | null>(null);
  const [key, setKey] = useState(randomUUID);
  const list = useRef<ComponentRef<typeof ScrollView>>(null);
  const input = useRef<ComponentRef<typeof TextInput>>(null);
  const mention = mentionOf(text, caret);
  const found = useFound(mention?.query ?? "");

  useFocusEffect(
    useCallback(() => {
      void signingLeft();
    }, [signingLeft]),
  );

  // Tag the record chosen in the search, and take @ and the text after it out of the message.
  function pick(record: AssistantRecord) {
    if (!mention) {
      return;
    }
    setText(text.slice(0, mention.start) + text.slice(mention.start + mention.query.length + 1));
    setCaret(null);
    if (tags.length < TAGS_PER_MESSAGE && !tags.some((tag) => keyOf(tag) === keyOf(record))) {
      setTags([...tags, record]);
    }
  }

  // A message refused at once at the daily limit is not kept: the message box keeps its text and its document.
  async function send(words: string, references: AssistantRecord[], fromComposer: boolean) {
    const answer = await assistant.send(words, references, key);
    if (answer) {
      setKey(randomUUID());
    }
    if (answer === "kept") {
      setTags([]);
      if (fromComposer) {
        setText("");
      }
    }
  }

  const messages = conversation?.messages ?? [];
  const records = Object.values(conversation?.records ?? {});
  const empty = !text.trim();
  return (
    <Screen
      title={conversation?.title ?? t("assistant.title")}
      scroll={false}
      footer={
        conversation && (
          <SafeAreaView edges={["bottom", "left", "right"]} style={styles.footer}>
            <View style={styles.footerInner}>
              <ActionProblem
                problem={assistant.problem?.load ?? null}
                gone={t("assistant.gone")}
                onRetry={assistant.problem?.retry ?? (() => undefined)}
              />
              <Pills
                testID="assistant-mode"
                options={MODES.map((mode) => ({ value: mode, label: t(`assistant.mode.${mode}`) }))}
                chosen={conversation.mode}
                onChoose={(mode) => void assistant.setMode(mode)}
              />
              <Text style={shared.detail}>{t(`assistant.modeHint.${conversation.mode}`)}</Text>
              {tags.length > 0 && (
                <View style={styles.chips}>
                  {tags.map((tag) => (
                    <Pressable
                      key={keyOf(tag)}
                      testID={`assistant-tag-${tag.model}-${tag.id}`}
                      accessibilityRole="button"
                      accessibilityLabel={t("assistant.attached", { name: tag.code || tag.name })}
                      style={styles.attached}
                      onPress={() => setTags(tags.filter((kept) => keyOf(kept) !== keyOf(tag)))}
                    >
                      <Icon name={tag.type ? recordIcon(tag.model) : "paperclip"} size={16} />
                      <Text style={styles.attachedText} numberOfLines={1}>
                        {tag.code || tag.name}
                      </Text>
                      <Icon name="close" size={16} />
                    </Pressable>
                  ))}
                </View>
              )}
              {mention && <Found query={mention.query} found={found} onPick={pick} />}
              <View style={styles.row}>
                <TextInput
                  ref={input}
                  testID="assistant-text"
                  accessibilityLabel={t("assistant.write")}
                  placeholder={t("assistant.write")}
                  placeholderTextColor={colors.textMuted}
                  style={styles.input}
                  multiline
                  maxLength={4000}
                  value={text}
                  onChangeText={(typed) => {
                    setText(typed);
                    setCaret(null);
                  }}
                  onSelectionChange={(event) => setCaret(event.nativeEvent.selection.start)}
                />
                <Pressable
                  testID="assistant-send"
                  accessibilityRole="button"
                  accessibilityLabel={t("assistant.send")}
                  accessibilityState={{ disabled: empty || sending }}
                  disabled={empty || sending}
                  style={[styles.send, (empty || sending) && styles.sendDisabled]}
                  onPress={() => void send(text.trim(), tags, true)}
                >
                  <Icon name="send" size={20} color={colors.textOnPrimary} />
                </Pressable>
              </View>
            </View>
          </SafeAreaView>
        )
      }
    >
      <ScrollView
        ref={list}
        contentContainerStyle={styles.messages}
        keyboardShouldPersistTaps="handled"
        onContentSizeChange={() => list.current?.scrollToEnd({ animated: false })}
      >
        <LoadNotice load={load as Load<unknown>} gone={t("assistant.gone")} onRetry={assistant.reload} />
        {conversation && !messages.length && <EmptyState icon="robot-outline" text={t("assistant.empty")} />}
        {conversation && !messages.length && assistant.starters.length > 0 && (
          <View style={styles.starters}>
            {assistant.starters.map((starter) => (
              <Pressable
                key={starter.id}
                testID={`starter-${starter.id}`}
                accessibilityRole="button"
                disabled={sending}
                style={styles.starter}
                onPress={() => void send(starter.text, [], false)}
              >
                <Text style={shared.text}>{starter.text}</Text>
              </Pressable>
            ))}
          </View>
        )}
        {messages.map((message, index) => {
          if (message.role === "person") {
            return message.action ? null : <PersonBubble key={message.id} message={message} />;
          }
          if (!showsAnything(message)) {
            return null;
          }
          return (
            <ReplyView
              key={message.id}
              reply={message}
              records={records}
              shownBefore={shownBefore(messages, index)}
              open={!sending && index === messages.length - 1}
              given={answerOf(messages, index)}
              sending={sending}
              deciding={assistant.deciding}
              onAnswer={(words, chosen) => void send(words, chosen, false)}
              onWrite={() => input.current?.focus()}
              onDecide={(actionId, verb, acknowledged, chosen) =>
                void assistant.decide(actionId, verb, acknowledged, chosen)
              }
              onSign={assistant.openSigning}
            />
          );
        })}
      </ScrollView>
    </Screen>
  );
}

// The records found for the text typed after @, once the typing pauses; a search the typing moved past is dropped.
function useFound(query: string): { query: string; records: AssistantRecord[] } | null {
  const { call } = useSession();
  const [found, setFound] = useState<{ query: string; records: AssistantRecord[] } | null>(null);
  useEffect(() => {
    if (!query) {
      return;
    }
    let current = true;
    const timer = setTimeout(() => {
      void call<{ records: AssistantRecord[] }>(`/assistant/records?q=${encodeURIComponent(query)}`)
        .then((answer) => answer?.records ?? [])
        .catch(() => [])
        .then((records) => {
          if (current) {
            setFound({ query, records });
          }
        });
    }, SEARCH_DELAY);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [call, query]);
  return found;
}

// The search after @: what to type, that it is searching, or the records found, each of which tags the message.
function Found({
  query,
  found,
  onPick,
}: Readonly<{
  query: string;
  found: { query: string; records: AssistantRecord[] } | null;
  onPick: (record: AssistantRecord) => void;
}>) {
  const t = useT();
  const records = found?.query === query ? found.records : null;
  let note = "";
  if (!query) {
    note = t("assistant.typeToFind");
  } else if (!records) {
    note = t("assistant.searching");
  } else if (!records.length) {
    note = t("assistant.noRecord");
  }
  return (
    <View testID="assistant-found" accessibilityLabel={t("assistant.records")} style={styles.found}>
      {note ? (
        <Text style={shared.detail}>{note}</Text>
      ) : (
        records?.map((record) => (
          <Pressable
            key={keyOf(record)}
            testID={`assistant-found-${record.model}-${record.id}`}
            accessibilityRole="button"
            accessibilityLabel={t("assistant.tag", { name: record.code || record.name })}
            style={({ pressed }) => [styles.foundRow, pressed && styles.foundPressed]}
            onPress={() => onPick(record)}
          >
            <Icon name={recordIcon(record.model)} size={18} color={colors.primary} />
            <View style={styles.foundText}>
              <Text style={shared.label} numberOfLines={1}>
                {record.code || record.name}
              </Text>
              {!!record.code && record.name !== record.code && (
                <Text style={shared.detail} numberOfLines={1}>
                  {record.name}
                </Text>
              )}
            </View>
            <Text style={shared.detail} numberOfLines={1}>
              {record.type}
            </Text>
          </Pressable>
        ))
      )}
    </View>
  );
}

function PersonBubble({ message }: Readonly<{ message: PersonMessage }>) {
  return (
    <View testID={`person-${message.id}`} style={styles.person}>
      {!!message.text && <Text style={[shared.text, styles.personText]}>{message.text}</Text>}
      {message.records.length > 0 && (
        <View style={styles.chips}>
          {message.records.map((record) => (
            <RecordChip key={`${record.model}:${record.id}`} record={record} />
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  starters: { flexDirection: "row", flexWrap: "wrap", gap: space.sm },
  starter: {
    paddingHorizontal: space.md,
    paddingVertical: space.sm,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.border,
  },
  messages: { ...content, paddingBottom: space.lg, flexGrow: 1, gap: space.lg },
  person: {
    alignSelf: "flex-end",
    maxWidth: "85%",
    gap: space.xs,
    backgroundColor: colors.primaryLight,
    borderRadius: radius.surface,
    paddingHorizontal: space.md,
    paddingVertical: space.sm,
  },
  personText: { color: colors.text },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space.xs },
  footer: { backgroundColor: colors.surface, borderTopWidth: 1, borderTopColor: colors.border },
  footerInner: {
    width: "100%",
    maxWidth: layout.contentWidth,
    alignSelf: "center",
    paddingHorizontal: space.md,
    paddingVertical: space.sm,
    gap: space.sm,
  },
  attached: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: space.xs,
    maxWidth: 260,
    minHeight: 32,
    borderRadius: radius.pill,
    backgroundColor: colors.secondaryLight,
    paddingHorizontal: space.md,
  },
  attachedText: { flexShrink: 1, fontSize: fontSize.sm, color: colors.text },
  found: {
    maxHeight: 240,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.control,
    backgroundColor: colors.surface,
    paddingVertical: space.xs,
    paddingHorizontal: space.sm,
    gap: space.xs,
    overflow: "hidden",
  },
  foundRow: { flexDirection: "row", alignItems: "center", gap: space.sm, minHeight: 44, paddingHorizontal: space.xs },
  foundPressed: { backgroundColor: colors.primaryLight },
  foundText: { flex: 1 },
  row: { flexDirection: "row", alignItems: "flex-end", gap: space.xs },
  input: {
    flex: 1,
    minHeight: 44,
    maxHeight: 120,
    borderWidth: 1,
    borderColor: colors.borderControl,
    borderRadius: radius.control,
    paddingHorizontal: space.lg,
    paddingTop: 11,
    paddingBottom: 11,
    fontSize: fontSize.md,
    color: colors.text,
    backgroundColor: colors.surface,
  },
  send: {
    width: 44,
    height: 44,
    borderRadius: radius.pill,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  sendDisabled: { opacity: 0.4 },
});
