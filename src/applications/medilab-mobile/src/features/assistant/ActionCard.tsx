import { router } from "expo-router";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import type { AssistantActionState } from "../../api";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { Badge, type BadgeTone } from "../shared/Badge";
import { Button } from "../shared/Button";
import { Icon } from "../shared/Icon";
import { ChangeSummary } from "./ChangeSummary";
import { PlanLines } from "./PlanLines";
import { RecordChip } from "./RecordChip";
import type { ShownAction } from "./reducer";
import { recordPath, signedDocument, signingPath } from "./records";
import { timeOf } from "./times";

const TONES: Record<AssistantActionState, BadgeTone> = {
  proposed: "warning",
  waiting: "muted",
  done: "success",
  refused: "danger",
  failed: "danger",
  cancelled: "muted",
  signing: "warning",
  skipped: "muted",
};

// The kinds of change whose document the card does not name above what it changes, as the web's card.
const UNNAMED_KINDS = new Set(["schedule", "files"]);

/** A change the assistant proposes or made, as the web's card: what it changes, as values, a document's lines or the
 * bookings a schedule moves, or, for a plan's card, each of its changes with its state; its state, Do it and Wait while
 * the person decides, a spinner while it is made, then the records it created or changed as chips, unless its
 * confirmation under the card names them, and when the person made it. A change waiting for a signature opens the app's
 * signing screen of its document, or says the document is signed on the web. */
export function ActionCard({
  action,
  busy,
  sending,
  onDecide,
}: Readonly<{ action: ShownAction; busy: boolean; sending: boolean; onDecide: (verb: "do" | "wait") => void }>) {
  const t = useT();
  const { language } = useSession();
  const summary = action.summary ?? {};
  const lines = action.actions ?? [];
  const open = action.state === "proposed" || action.state === "waiting";
  const confirmed = action.state === "done" && Boolean(action.confirmation);
  const named = !action.records.length && !lines.length && !UNNAMED_KINDS.has(summary.kind ?? "");
  const document = named ? summary.document : null;
  const documentPath = document ? recordPath(document) : null;

  return (
    <View testID={`action-${action.id}`} style={[shared.card, styles.card]}>
      <View style={styles.head}>
        <Icon name="file-edit-outline" size={20} color={colors.primary} />
        <Text style={[shared.label, styles.label]}>
          {(action.state === "done" && action.done_label) || action.label}
        </Text>
        <Badge label={t(`assistant.state.${action.state}`)} tone={TONES[action.state] ?? "muted"} />
      </View>
      {document && (
        <Pressable
          accessibilityRole={documentPath ? "link" : "text"}
          disabled={!documentPath}
          onPress={documentPath ? () => router.push(documentPath) : undefined}
        >
          <Text style={[shared.detail, documentPath && styles.link]} numberOfLines={1}>
            {document.name}
          </Text>
        </Pressable>
      )}
      <ChangeSummary summary={summary} />
      {lines.length > 0 && <PlanLines lines={lines} open={open} confirmed={confirmed} />}
      {!!action.records.length && !action.confirmation && (
        <View style={styles.chips}>
          {action.records.map((record) => (
            <RecordChip key={`${record.model}:${record.id}`} record={record} />
          ))}
        </View>
      )}
      {!!action.result?.refused && (
        <Text accessibilityRole="alert" style={shared.error}>
          {action.result.message || action.result.refused}
        </Text>
      )}
      {open && busy && (
        <View style={styles.making}>
          <ActivityIndicator color={colors.primary} />
          <Text style={shared.detail}>{t(lines.length ? "assistant.makingAll" : "assistant.making")}</Text>
        </View>
      )}
      {open && !busy && (
        <View style={styles.buttons}>
          <Button
            testID={`action-${action.id}-do`}
            label={t("assistant.doIt")}
            tone="primary"
            compact
            disabled={sending}
            onPress={() => onDecide("do")}
          />
          {action.state === "proposed" && (
            <Button
              testID={`action-${action.id}-wait`}
              label={t("assistant.wait")}
              compact
              disabled={sending}
              onPress={() => onDecide("wait")}
            />
          )}
        </View>
      )}
      {action.state === "signing" && <Signing action={action} />}
      {!!action.decidedAt && (
        <Text style={shared.detail}>
          {t(action.state === "done" ? "assistant.doneBy" : "assistant.triedBy", { time: timeOf(action.decidedAt, language) })}
        </Text>
      )}
    </View>
  );
}

function Signing({ action }: Readonly<{ action: ShownAction }>) {
  const t = useT();
  const path = signingPath(signedDocument(action));
  if (!path) {
    return <Text style={shared.detail}>{t("assistant.signOnWeb")}</Text>;
  }
  return (
    <View style={styles.buttons}>
      <Button
        testID={`action-${action.id}-sign`}
        label={t("assistant.sign")}
        icon="draw"
        tone="primary"
        compact
        onPress={() => router.push(path)}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: space.sm },
  head: { flexDirection: "row", alignItems: "center", gap: space.sm },
  label: { flex: 1 },
  link: { color: colors.primary, textDecorationLine: "underline" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space.xs },
  making: { flexDirection: "row", alignItems: "center", gap: space.sm },
  buttons: { flexDirection: "row", gap: space.sm },
});
