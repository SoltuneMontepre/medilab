import { ActivityIndicator, StyleSheet, Text, View } from "react-native";

import type { AssistantLineState, AssistantPlanLine } from "../../api";
import { useT } from "../../locale";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { Icon, type IconName } from "../shared/Icon";
import { ChangeSummary } from "./ChangeSummary";
import { RecordChip } from "./RecordChip";

const MARKS: Record<Exclude<AssistantLineState, "running">, { icon: IconName; color: string }> = {
  proposed: { icon: "circle-outline", color: colors.textMuted },
  done: { icon: "check-circle", color: colors.success },
  failed: { icon: "close-circle", color: colors.danger },
  skipped: { icon: "skip-next-circle-outline", color: colors.textMuted },
};

/** The changes of a plan's card, which one Do it makes in order: each with its state, what it changes while the person
 * decides, why it was not made, and the records it made or changed unless the card's confirmation names them. */
export function PlanLines({
  lines,
  open,
  confirmed,
}: Readonly<{ lines: AssistantPlanLine[]; open: boolean; confirmed: boolean }>) {
  const t = useT();
  return (
    <View style={styles.lines}>
      {lines.map((line, index) => {
        const mark = line.state === "running" ? null : (MARKS[line.state] ?? MARKS.proposed);
        const label = line.state === "done" ? line.done_label || line.label : line.label;
        return (
          <View key={line.id ?? index} testID={`plan-line-${index}`} style={styles.line}>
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
              {open && line.summary && <ChangeSummary summary={line.summary} />}
              {line.state === "failed" && !!line.message && (
                <Text accessibilityRole="alert" style={shared.error}>
                  {line.message}
                </Text>
              )}
              {line.state === "skipped" && <Text style={shared.detail}>{t("assistant.planLine.skipped")}</Text>}
              {!confirmed && line.records.length > 0 && (
                <View style={styles.chips}>
                  {line.records.map((record) => (
                    <RecordChip key={`${record.model}:${record.id}`} record={record} />
                  ))}
                </View>
              )}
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
  head: { flexDirection: "row", alignItems: "center", gap: space.sm },
  label: { flex: 1 },
  skipped: { color: colors.textMuted },
  body: { gap: space.xs, paddingLeft: 18 + space.sm },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: space.xs },
});
