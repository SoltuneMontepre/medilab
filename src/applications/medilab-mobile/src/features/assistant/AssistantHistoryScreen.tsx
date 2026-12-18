import { router } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import type { AssistantAction, AssistantConversation } from "../../api";
import { useReloadOnReturn } from "../../focus";
import { useLoad } from "../../load";
import { useT } from "../../locale";
import { useAction } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { BottomSheet } from "../shared/BottomSheet";
import { Button } from "../shared/Button";
import { Icon } from "../shared/Icon";
import { NavButton } from "../shared/Navbar";
import { RecordList } from "../shared/RecordList";
import { Screen } from "../shared/Screen";
import { timeOf } from "./times";

/** A change waiting for the person, with the conversation it was proposed in. */
type WaitingAction = AssistantAction & { conversation: AssistantConversation | null };

interface History {
  conversations: AssistantConversation[];
  waiting: WaitingAction[];
}

const conversationPath = (id: number | string) => ({ pathname: "/assistant/[id]", params: { id: String(id) } }) as const;

/** The person's conversations with the assistant, newest first, each renamed or deleted from its menu, under the
 * changes they kept for later, each opening the conversation it was proposed in. */
export function AssistantHistoryScreen() {
  const t = useT();
  const { call } = useSession();
  const [chosen, setChosen] = useState<AssistantConversation | null>(null);

  const read = useCallback(async (): Promise<History> => {
    const [listed, waiting] = await Promise.all([
      call<{ conversations: AssistantConversation[] }>("/assistant/conversations"),
      call<{ actions: WaitingAction[] }>("/assistant/actions?state=waiting"),
    ]);
    return { conversations: listed?.conversations ?? [], waiting: waiting?.actions ?? [] };
  }, [call]);
  const { load, reload, refresh } = useLoad(read);
  useReloadOnReturn(refresh);

  const history = load.state === "ready" ? load.value : { conversations: [], waiting: [] };
  return (
    <Screen
      title={t("assistant.title")}
      scroll={false}
      actions={
        <NavButton testID="assistant-new" icon="plus" label={t("assistant.new")} onPress={() => router.push(conversationPath("new"))} />
      }
    >
      <RecordList
        load={load}
        items={history.conversations}
        keyOf={(conversation) => conversation.id}
        renderItem={(conversation) => <ConversationRow conversation={conversation} onMenu={() => setChosen(conversation)} />}
        icon="robot-outline"
        empty={t("assistant.historyEmpty")}
        onRetry={reload}
        onRefresh={refresh}
        header={history.waiting.length ? <WaitingChanges actions={history.waiting} /> : undefined}
      />
      <ConversationMenu conversation={chosen} onClose={() => setChosen(null)} onChanged={refresh} />
    </Screen>
  );
}

function WaitingChanges({ actions }: Readonly<{ actions: WaitingAction[] }>) {
  const t = useT();
  return (
    <View style={styles.waiting} testID="assistant-waiting">
      <Text accessibilityRole="header" style={shared.heading}>
        {t("assistant.waitingChanges")}
      </Text>
      {actions.map((action) => (
        <Pressable
          key={action.id}
          testID={`waiting-${action.id}`}
          accessibilityRole="button"
          accessibilityLabel={[action.label, action.conversation?.title].filter(Boolean).join(", ")}
          disabled={!action.conversation}
          style={({ pressed }) => [shared.card, styles.row, pressed && styles.pressed]}
          onPress={() => action.conversation && router.push(conversationPath(action.conversation.id))}
        >
          <Icon name="file-edit-outline" size={20} color={colors.warning} />
          <View style={styles.text}>
            <Text style={shared.label} numberOfLines={2}>
              {action.label}
            </Text>
            {!!action.conversation && (
              <Text style={shared.detail} numberOfLines={1}>
                {action.conversation.title}
              </Text>
            )}
          </View>
        </Pressable>
      ))}
    </View>
  );
}

function ConversationRow({ conversation, onMenu }: Readonly<{ conversation: AssistantConversation; onMenu: () => void }>) {
  const t = useT();
  const { language } = useSession();
  return (
    <View style={[shared.card, styles.row]}>
      <Pressable
        testID={`conversation-${conversation.id}`}
        accessibilityRole="button"
        accessibilityLabel={conversation.title}
        style={styles.text}
        onPress={() => router.push(conversationPath(conversation.id))}
        onLongPress={onMenu}
      >
        <Text style={shared.label} numberOfLines={2}>
          {conversation.title}
        </Text>
        <Text style={shared.detail}>
          {[timeOf(conversation.last_used_at, language), t(`assistant.mode.${conversation.mode}`)].filter(Boolean).join(" · ")}
        </Text>
      </Pressable>
      <Pressable
        testID={`conversation-${conversation.id}-menu`}
        accessibilityRole="button"
        accessibilityLabel={t("assistant.menu", { name: conversation.title })}
        hitSlop={6}
        style={({ pressed }) => [styles.menu, pressed && styles.pressed]}
        onPress={onMenu}
      >
        <Icon name="dots-vertical" size={22} color={colors.textSecondary} />
      </Pressable>
    </View>
  );
}

// Renames or deletes the conversation; deleting asks once more.
function ConversationMenu({
  conversation,
  onClose,
  onChanged,
}: Readonly<{ conversation: AssistantConversation | null; onClose: () => void; onChanged: () => Promise<unknown> }>) {
  const t = useT();
  const { call } = useSession();
  const { problem, busy, run } = useAction();
  const [title, setTitle] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [shown, setShown] = useState<number | null>(null);

  if (conversation && shown !== conversation.id) {
    setShown(conversation.id);
    setTitle(conversation.title);
    setDeleting(false);
  }

  function close() {
    setShown(null);
    onClose();
  }

  function change(request: () => Promise<unknown>) {
    void run(async () => {
      await request();
      await onChanged();
      close();
    });
  }

  const path = conversation ? `/assistant/conversations/${conversation.id}` : "";
  return (
    <BottomSheet visible={Boolean(conversation)} title={conversation?.title ?? ""} onClose={close} testID="assistant-menu">
      <ActionProblem problem={problem?.load ?? null} gone={t("assistant.gone")} onRetry={problem?.retry ?? (() => undefined)} />
      {deleting ? (
        <>
          <Text style={shared.text}>{t("assistant.deleteConfirm")}</Text>
          <View style={styles.buttons}>
            <Button
              testID="assistant-delete-confirm"
              label={t("assistant.delete")}
              tone="danger"
              disabled={busy}
              onPress={() => change(() => call(path, { method: "DELETE" }))}
            />
            <Button label={t("assistant.cancel")} onPress={() => setDeleting(false)} />
          </View>
        </>
      ) : (
        <>
          <Text style={shared.detail}>{t("assistant.renameTitle")}</Text>
          <TextInput
            testID="assistant-title"
            accessibilityLabel={t("assistant.renameTitle")}
            style={shared.input}
            maxLength={200}
            value={title}
            onChangeText={setTitle}
          />
          <View style={styles.buttons}>
            <Button
              testID="assistant-rename"
              label={t("assistant.save")}
              tone="primary"
              disabled={busy || !title.trim()}
              onPress={() => change(() => call(path, { method: "PATCH", body: { title: title.trim() } }))}
            />
            <Button testID="assistant-delete" label={t("assistant.delete")} icon="delete-outline" onPress={() => setDeleting(true)} />
          </View>
        </>
      )}
    </BottomSheet>
  );
}

const styles = StyleSheet.create({
  waiting: { gap: space.sm, paddingBottom: space.sm },
  row: { flexDirection: "row", alignItems: "center", gap: space.sm },
  text: { flex: 1, gap: 2 },
  pressed: { backgroundColor: colors.primaryLight },
  menu: { width: 40, height: 40, alignItems: "center", justifyContent: "center", borderRadius: 20 },
  buttons: { flexDirection: "row", flexWrap: "wrap", gap: space.sm },
});
