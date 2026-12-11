import { StyleSheet, Text, View } from "react-native";

import type {
  AssistantFieldChange,
  AssistantMove,
  AssistantRecord,
  AssistantSlot,
  AssistantSummary,
  AssistantSummaryLine,
} from "../../api";
import type { Locale } from "../../i18n";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { Badge, type BadgeTone } from "../shared/Badge";
import { Icon, type IconName } from "../shared/Icon";
import { RecordChip } from "./RecordChip";
import { plainText, readableDate, readableTime } from "./text";

// The most lines of a document or moves of a schedule a card lists; the rest are counted.
const LISTED = 10;

const LINE_ICONS: Record<AssistantSummaryLine["state"], IconName> = {
  added: "plus-circle-outline",
  changed: "pencil-outline",
  removed: "minus-circle-outline",
};

const MOVE_TONES: Record<AssistantMove["state"], BadgeTone> = {
  safe: "success",
  at_risk: "warning",
  conflict: "danger",
};

// A document a summary names by its model, id and name, as a chip.
export function chipOf(document: { model: string; id: number; name: string }): AssistantRecord {
  return { ...document, type: "", icon: "", code: "", status: "" };
}

/** A slot as the person reads it: its start, and its end's time, or its end's day too when it ends on another day. */
export function period(slot: AssistantSlot | null, language: Locale): string {
  if (!slot?.start) {
    return "";
  }
  const start = readableDate(slot.start, language);
  if (!slot.end) {
    return start;
  }
  const sameDay = slot.end.slice(0, 10) === slot.start.slice(0, 10);
  return `${start} – ${(sameDay && readableTime(slot.end, language)) || readableDate(slot.end, language)}`;
}

/** What a change does, as the web's card shows it: each changed value before, struck through, and after; each line of
 * the document it adds, changes or removes with its own values; each booking a change to a schedule moves with its
 * machine, its slot before and after and whether the move is safe; and the files it attaches. A list shows its first
 * ten and how many more. */
export function ChangeSummary({ summary }: Readonly<{ summary: AssistantSummary }>) {
  const changes = summary.changes ?? [];
  const lines = summary.lines ?? [];
  const moves = summary.kind === "schedule" ? (summary.moves ?? []) : [];
  const files = summary.kind === "files" ? (summary.files ?? []) : [];
  return (
    <>
      {changes.length > 0 && (
        <View style={styles.changes}>
          {changes.map((change, index) => (
            <Change key={index} change={change} />
          ))}
        </View>
      )}
      {lines.length > 0 && (
        <View style={styles.changes}>
          {lines.slice(0, LISTED).map((line, index) => (
            <Line key={index} line={line} />
          ))}
          <More count={lines.length - LISTED} />
        </View>
      )}
      {moves.length > 0 && (
        <View style={styles.changes}>
          {moves.slice(0, LISTED).map((move, index) => (
            <Move key={index} move={move} />
          ))}
          <More count={Math.max(summary.moves_count ?? 0, moves.length) - Math.min(moves.length, LISTED)} />
        </View>
      )}
      {summary.kind === "files" && (
        <View style={styles.changes}>
          <View style={styles.values}>
            {summary.document && <RecordChip record={chipOf(summary.document)} />}
            {!!summary.label && <Text style={shared.detail}>{summary.label}</Text>}
          </View>
          {files.map((file) => (
            <View key={file.id} style={styles.values}>
              <Icon name={file.mimetype.startsWith("image/") ? "image-outline" : "file-outline"} size={16} />
              <Text style={[shared.text, styles.shrink]} numberOfLines={1}>
                {file.name}
              </Text>
            </View>
          ))}
        </View>
      )}
    </>
  );
}

// A changed value: its name, then its value before, struck through, and after.
function Change({ change }: Readonly<{ change: AssistantFieldChange }>) {
  const { language } = useSession();
  const before = change.before ? plainText(String(change.before), language) : "";
  const after = change.after ? plainText(String(change.after), language) : "";
  return (
    <View style={styles.change}>
      <Text style={shared.detail}>{change.field}</Text>
      <View style={styles.values}>
        {!!before && (
          <Text style={[shared.text, styles.before]} textBreakStrategy="simple">
            {before}
          </Text>
        )}
        {!!before && <Icon name="arrow-right" size={16} color={colors.textMuted} />}
        <Text style={[shared.text, styles.after]} textBreakStrategy="simple">
          {after || "—"}
        </Text>
      </View>
    </View>
  );
}

// A line of the document: whether it is added, changed or removed, named for those who do not see the icon, its label,
// struck through when removed, and its own changed values.
function Line({ line }: Readonly<{ line: AssistantSummaryLine }>) {
  const t = useT();
  const { language } = useSession();
  const state = t(`assistant.line.${line.state}`);
  return (
    <View style={styles.line} accessible accessibilityLabel={`${state}: ${line.label}`}>
      <Icon name={LINE_ICONS[line.state] ?? "pencil-outline"} size={16} color={colors.textMuted} />
      <View style={styles.shrink}>
        <Text style={[shared.text, line.state === "removed" && styles.removed]}>{line.label}</Text>
        {line.changes.map((change, index) => (
          <Text key={index} style={shared.detail}>
            {`${change.field}: `}
            {!!change.before && <Text style={styles.removed}>{plainText(change.before, language)}</Text>}
            {change.before ? " → " : ""}
            <Text style={styles.lineAfter}>{change.after ? plainText(change.after, language) : "—"}</Text>
          </Text>
        ))}
      </View>
    </View>
  );
}

// A booking a change to the schedule moves: the booking, its machine and whether the move is safe, then its slot
// before, struck through, and after.
function Move({ move }: Readonly<{ move: AssistantMove }>) {
  const t = useT();
  const { language } = useSession();
  const before = period(move.from, language);
  return (
    <View style={styles.change}>
      <View style={styles.values}>
        <RecordChip record={chipOf(move.record)} />
        {!!move.machine && (
          <Text style={[shared.detail, styles.shrink]} numberOfLines={1}>
            {move.machine}
          </Text>
        )}
        {MOVE_TONES[move.state] && <Badge label={t(`assistant.move.${move.state}`)} tone={MOVE_TONES[move.state]} />}
      </View>
      <View style={styles.values}>
        {!!before && (
          <Text style={[shared.text, styles.before]} textBreakStrategy="simple">
            {before}
          </Text>
        )}
        <Icon name="arrow-right" size={16} color={colors.textMuted} />
        <Text style={[shared.text, styles.after]} textBreakStrategy="simple">
          {period(move.to, language) || "—"}
        </Text>
      </View>
    </View>
  );
}

function More({ count }: Readonly<{ count: number }>) {
  const t = useT();
  return count > 0 ? <Text style={shared.detail}>{t("assistant.more", { count })}</Text> : null;
}

const styles = StyleSheet.create({
  changes: { gap: space.sm, borderLeftWidth: 2, borderLeftColor: colors.border, paddingLeft: space.sm },
  change: { gap: 2 },
  values: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: space.xs },
  before: { flexShrink: 1, color: colors.textMuted, textDecorationLine: "line-through" },
  after: { flexShrink: 1, fontWeight: "600" },
  line: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  removed: { textDecorationLine: "line-through" },
  lineAfter: { color: colors.text },
  shrink: { flexShrink: 1 },
});
