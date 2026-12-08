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
import { RecordChip } from "./RecordChip";
import type { ShownAction } from "./reducer";
import { recordPath, signedDocument, signingPath } from "./records";
import { plainText } from "./text";
import { timeOf } from "./times";

const TONES: Record<AssistantActionState, BadgeTone> = {
  proposed: "warning",
  waiting: "muted",
  done: "success",
  refused: "danger",
  failed: "danger",
  cancelled: "muted",
  signing: "warning",
};

/** A change the assistant proposes or made, as the web's card: what it changes, each value or booking slot before and
 * after, its state, Do it and Wait while the person decides, a spinner while it is made, then the records it created or
 * changed as chips, unless its confirmation under the card names them, and when the person made it. A change waiting for a signature opens the app's signing screen of its
 * document, or says the document is signed on the web. */
export function ActionCard({
  action,
  busy,
  sending,
  onDecide,
}: Readonly<{ action: ShownAction; busy: boolean; sending: boolean; onDecide: (verb: "do" | "wait") => void }>) {
  const t = useT();
  const { language } = useSession();
  const summary = action.summary ?? {};
  const open = action.state === "proposed" || action.state === "waiting";
  const document = summary.document;
  const documentPath = document && !action.records.length ? recordPath(document) : null;
  const readable = (value: string) => (value ? plainText(String(value), language) : "");

  return (
    <View testID={`action-${action.id}`} style={[shared.card, styles.card]}>
      <View style={styles.head}>
        <Icon name="file-edit-outline" size={20} color={colors.primary} />
        <Text style={[shared.label, styles.label]}>{action.label}</Text>
        <Badge label={t(`assistant.state.${action.state}`)} tone={TONES[action.state] ?? "muted"} />
      </View>
      {document && !action.records.length && (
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
      {!!summary.changes?.length && (
        <View style={styles.changes}>
          {summary.changes.map((change, index) => (
            <Change key={index} name={change.field} before={readable(change.before)} after={readable(change.after)} />
          ))}
        </View>
      )}
      {!!summary.bookings?.length && (
        <View style={styles.changes}>
          {summary.bookings.map((booking, index) => (
            <Change key={index} name={booking.name} before={readable(booking.before)} after={readable(booking.after)} />
          ))}
        </View>
      )}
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
          <Text style={shared.detail}>{t("assistant.making")}</Text>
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

function Change({ name, before, after }: Readonly<{ name: string; before: string; after: string }>) {
  return (
    <View style={styles.change}>
      <Text style={shared.detail}>{name}</Text>
      <View style={styles.values}>
        {!!before && <Text style={[shared.text, styles.before]}>{before}</Text>}
        {!!before && <Icon name="arrow-right" size={16} color={colors.textMuted} />}
        <Text style={[shared.text, styles.after]}>{after || "—"}</Text>
      </View>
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
  changes: { gap: space.sm, borderLeftWidth: 2, borderLeftColor: colors.border, paddingLeft: space.sm },
  change: { gap: 2 },
  values: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: space.xs },
  before: { color: colors.textMuted, textDecorationLine: "line-through" },
  after: { fontWeight: "600" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space.xs },
  making: { flexDirection: "row", alignItems: "center", gap: space.sm },
  buttons: { flexDirection: "row", gap: space.sm },
});
