import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import type { AssistantLineState, AssistantPlanLine } from "../../api";
import { useT } from "../../locale";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { Icon, type IconName } from "../shared/Icon";
import { ChangeSummary, chipOf } from "./ChangeSummary";
import { RecordChip } from "./RecordChip";

const MARKS: Record<Exclude<AssistantLineState, "running">, { icon: IconName; color: string }> = {
  proposed: { icon: "circle-outline", color: colors.textMuted },
  done: { icon: "check-circle", color: colors.success },
  failed: { icon: "close-circle", color: colors.danger },
  skipped: { icon: "skip-next-circle-outline", color: colors.textMuted },
};

/** The ids of the lines left out once the person unticks or ticks the line at `index`: unticking a line unticks every
 * line that depends on it, and ticking one ticks every line it depends on, so Do it never makes a change without one it
 * needs. */
export function toggledLeftOut(lines: AssistantPlanLine[], leftOut: number[], index: number): number[] {
  const unticking = !leftOut.includes(lines[index].id);
  const linked = new Set([index]);
  let grew = true;
  while (grew) {
    grew = false;
    lines.forEach((line, other) => {
      const joins = unticking
        ? (line.after ?? []).some((earlier) => linked.has(earlier))
        : [...linked].some((found) => (lines[found].after ?? []).includes(other));
      if (!linked.has(other) && joins) {
        linked.add(other);
        grew = true;
      }
    });
  }
  const ids = [...linked].map((found) => lines[found].id);
  const kept = leftOut.filter((id) => !ids.includes(id));
  return unticking ? [...kept, ...ids] : kept;
}

/** The changes of a plan's card, which one Do it makes in order: each with its state, the record it changes, so two
 * changes of the same kind are told apart, what it changes while the person decides, why it was not made or not
 * attempted, and the other records it made or changed unless the card's confirmation names them. While the card waits
 * and `onToggle` is given, each change has a tick box, unticked for those in `leftOut`. */
export function PlanLines({
  lines,
  open,
  confirmed,
  leftOut = [],
  onToggle,
}: Readonly<{
  lines: AssistantPlanLine[];
  open: boolean;
  confirmed: boolean;
  leftOut?: number[];
  onToggle?: (index: number) => void;
}>) {
  const t = useT();
  return (
    <View style={styles.lines}>
      {lines.map((line, index) => {
        const mark = line.state === "running" ? null : (MARKS[line.state] ?? MARKS.proposed);
        const label = line.state === "done" ? line.done_label || line.label : line.label;
        const document = line.summary?.document?.model ? line.summary.document : null;
        const records = line.records.filter(
          (record) => !document || record.model !== document.model || record.id !== document.id,
        );
        const choosable = open && !!onToggle && line.state === "proposed";
        const chosen = !leftOut.includes(line.id);
        return (
          <View key={line.id ?? index} testID={`plan-line-${index}`} style={[styles.line, choosable && styles.choosable]}>
            {choosable && (
              <Pressable
                testID={`plan-line-${index}-choose`}
                accessibilityRole="checkbox"
                accessibilityLabel={t("assistant.planLine.choose", { label })}
                accessibilityState={{ checked: chosen }}
                hitSlop={space.sm}
                onPress={() => onToggle(index)}
              >
                <Icon name={chosen ? "checkbox-marked" : "checkbox-blank-outline"} size={20} color={colors.primary} />
              </Pressable>
            )}
            <View style={[styles.lineText, choosable && styles.grow, choosable && !chosen && styles.leftOut]}>
            <View
              style={styles.head}
              accessible
              accessibilityLabel={`${label}, ${t(`assistant.planLine.${line.state}`)}`}
            >
              {mark ? (
                <Icon name={mark.icon} size={18} color={mark.color} />
              ) : (
                <ActivityIndicator size="small" color={colors.primary} />
              )}
              <Text style={[shared.text, styles.label, line.state === "skipped" && styles.skipped]}>{label}</Text>
            </View>
            <View style={styles.body}>
              {document && (
                <View style={styles.chips}>
                  <RecordChip record={chipOf(document)} />
                </View>
              )}
              {open && line.summary && <ChangeSummary summary={line.summary} />}
              {line.state === "failed" && !!line.message && (
                <Text accessibilityRole="alert" style={shared.error}>
                  {line.message}
                </Text>
              )}
              {line.state === "skipped" && (
                <Text style={shared.detail}>{line.message || t("assistant.planLine.skipped")}</Text>
              )}
              {!confirmed && records.length > 0 && (
                <View style={styles.chips}>
                  {records.map((record) => (
                    <RecordChip key={`${record.model}:${record.id}`} record={record} />
                  ))}
                </View>
              )}
            </View>
            </View>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  lines: { gap: space.sm },
  line: { gap: space.xs },
  choosable: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  lineText: { gap: space.xs },
  grow: { flex: 1 },
  leftOut: { opacity: 0.5 },
  head: { flexDirection: "row", alignItems: "center", gap: space.sm },
  label: { flex: 1 },
  skipped: { color: colors.textMuted },
  body: { gap: space.xs, paddingLeft: 18 + space.sm },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space.xs },
});
