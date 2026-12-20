import { router } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import type { AssistantActionState, AssistantWarning } from "../../api";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, radius, space } from "../../theme";
import { Badge, type BadgeTone } from "../shared/Badge";
import { Button } from "../shared/Button";
import { Icon } from "../shared/Icon";
import { ChangeSummary } from "./ChangeSummary";
import { PlanLines, toggledLeftOut } from "./PlanLines";
import { RecordChip } from "./RecordChip";
import type { ShownAction } from "./reducer";
import { recordPath } from "./records";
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
 * bookings a schedule moves, or, for a plan's card, each of its changes with its state; its state, the warnings the
 * person ticks, Do it and Wait while the person decides, a spinner while it is made, then the records it created or
 * changed as chips, unless its confirmation under the card names them, and when the person made it. Do it stays off
 * until each warning to acknowledge is ticked, and sends the positions of those ticked; on a plan's card it stays off
 * while no change is ticked, and sends the ids of those ticked. */
export function ActionCard({
  action,
  busy,
  sending,
  onDecide,
}: Readonly<{
  action: ShownAction;
  busy: boolean;
  sending: boolean;
  onDecide: (verb: "do" | "wait", acknowledged: number[], chosen?: number[]) => void;
}>) {
  const t = useT();
  const { language } = useSession();
  const [ticked, setTicked] = useState<number[]>([]);
  const [leftOut, setLeftOut] = useState<number[]>([]);
  const summary = action.summary ?? {};
  const warnings = summary.warnings ?? [];
  const acknowledged = warnings.every((warning, index) => !warning.acknowledge || ticked.includes(index));
  const lines = action.actions ?? [];
  const open = action.state === "proposed" || action.state === "waiting";
  const chosen = lines.map((line) => line.id).filter((id) => !leftOut.includes(id));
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
      {lines.length > 0 && (
        <PlanLines
          lines={lines}
          open={open}
          confirmed={confirmed}
          leftOut={leftOut}
          onToggle={busy || sending ? undefined : (index) => setLeftOut((before) => toggledLeftOut(lines, before, index))}
        />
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
      {open && warnings.length > 0 && (
        <Warnings
          actionId={action.id}
          warnings={warnings}
          ticked={ticked}
          disabled={busy}
          onTick={(index) =>
            setTicked((before) => (before.includes(index) ? before.filter((found) => found !== index) : [...before, index]))
          }
        />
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
            disabled={sending || !acknowledged || (lines.length > 0 && !chosen.length)}
            onPress={() =>
              onDecide(
                "do",
                [...ticked].sort((first, second) => first - second),
                lines.length ? chosen : undefined,
              )
            }
          />
          {action.state === "proposed" && (
            <Button
              testID={`action-${action.id}-wait`}
              label={t("assistant.wait")}
              compact
              disabled={sending}
              onPress={() => onDecide("wait", [])}
            />
          )}
        </View>
      )}
      {!!action.decidedAt && (
        <Text style={shared.detail}>
          {t(action.state === "done" ? "assistant.doneBy" : "assistant.triedBy", { time: timeOf(action.decidedAt, language) })}
        </Text>
      )}
    </View>
  );
}

// The summary's warnings on a soft yellow ground, as the web's card: each one to acknowledge with a tick box, the others
// with a warning sign.
function Warnings({
  actionId,
  warnings,
  ticked,
  disabled,
  onTick,
}: Readonly<{
  actionId: number;
  warnings: AssistantWarning[];
  ticked: number[];
  disabled: boolean;
  onTick: (index: number) => void;
}>) {
  return (
    <View style={styles.warnings}>
      {warnings.map((warning, index) =>
        warning.acknowledge ? (
          <Pressable
            key={warning.text}
            testID={`action-${actionId}-warning-${index}`}
            accessibilityRole="checkbox"
            accessibilityLabel={warning.text}
            accessibilityState={{ checked: ticked.includes(index), disabled }}
            disabled={disabled}
            style={styles.warning}
            onPress={() => onTick(index)}
          >
            <Icon
              name={ticked.includes(index) ? "checkbox-marked" : "checkbox-blank-outline"}
              size={20}
              color={colors.warning}
            />
            <Text style={[shared.text, styles.warningText]}>{warning.text}</Text>
          </Pressable>
        ) : (
          <View key={warning.text} style={styles.warning}>
            <Icon name="alert-outline" size={20} color={colors.warning} />
            <Text style={[shared.text, styles.warningText]}>{warning.text}</Text>
          </View>
        ),
      )}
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
  warnings: { gap: space.xs, padding: space.sm, borderRadius: radius.control, backgroundColor: colors.warningSoft },
  warning: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  warningText: { flex: 1 },
});
