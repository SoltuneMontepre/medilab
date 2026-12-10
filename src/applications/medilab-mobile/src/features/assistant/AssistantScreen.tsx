import { randomUUID } from "expo-crypto";
import { useLocalSearchParams } from "expo-router";
import { useRef, useState, type ComponentRef } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import type { AssistantMode, AssistantRecord } from "../../api";
import type { Load } from "../../load";
import { useT } from "../../locale";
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
import type { Conversation, PersonMessage, Reply } from "./reducer";
import { ReplyView } from "./ReplyView";
import { useAssistant } from "./useAssistant";

const MODES: AssistantMode[] = ["read_only", "ask_first", "act"];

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

/** A conversation with the assistant, as the web's panel: the person's messages and the assistant's replies, its mode
 * and the message box. The person's message of a Do it is left out, as its card shows it, and so is a reply that shows
 * nothing. Opened from a document's screen, the document is attached to the next message. */
export function AssistantScreen() {
  const t = useT();
  const params = useLocalSearchParams<{ id: string; model?: string; record?: string; name?: string }>();
  const assistant = useAssistant(params.id);
  const { conversation, load, sending } = assistant;
  const [attached, setAttached] = useState(() => attachedOf(params));
  const [text, setText] = useState("");
  const [key, setKey] = useState(randomUUID);
  const list = useRef<ComponentRef<typeof ScrollView>>(null);
  const input = useRef<ComponentRef<typeof TextInput>>(null);

  // A message refused at once at the daily limit is not kept: the message box keeps its text and its document.
  async function send(words: string, references: AssistantRecord[], fromComposer: boolean) {
    const answer = await assistant.send(words, references, key);
    if (answer) {
      setKey(randomUUID());
    }
    if (answer === "kept") {
      setAttached(null);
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
              {attached && (
                <Pressable
                  testID="assistant-attached"
                  accessibilityRole="button"
                  accessibilityLabel={t("assistant.attached", { name: attached.name })}
                  style={styles.attached}
                  onPress={() => setAttached(null)}
                >
                  <Icon name="paperclip" size={16} />
                  <Text style={styles.attachedText} numberOfLines={1}>
                    {attached.name}
                  </Text>
                  <Icon name="close" size={16} />
                </Pressable>
              )}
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
                  onChangeText={setText}
                />
                <Pressable
                  testID="assistant-send"
                  accessibilityRole="button"
                  accessibilityLabel={t("assistant.send")}
                  accessibilityState={{ disabled: empty || sending }}
                  disabled={empty || sending}
                  style={[styles.send, (empty || sending) && styles.sendDisabled]}
                  onPress={() => void send(text.trim(), attached ? [attached] : [], true)}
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
              onDecide={(actionId, verb) => void assistant.decide(actionId, verb)}
            />
          );
        })}
      </ScrollView>
    </Screen>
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
