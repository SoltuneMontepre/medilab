import { router } from "expo-router";
import { Pressable, StyleSheet, Text } from "react-native";

import type { AssistantRecord } from "../../api";
import { colors, fontSize, radius, space } from "../../theme";
import { Icon } from "../shared/Icon";
import { recordIcon, recordPath } from "./records";

/** A record the assistant names, as the web's chip: its type's icon, its code or name and its status. It opens the
 * record's screen when the app has one; `onPress`, such as answering a question with it, comes first. */
export function RecordChip({
  record,
  onPress,
  disabled = false,
  faded = false,
}: Readonly<{ record: AssistantRecord; onPress?: () => void; disabled?: boolean; faded?: boolean }>) {
  const path = recordPath(record);
  const press = onPress ?? (path ? () => router.push(path) : undefined);
  const label = record.code || record.name;
  return (
    <Pressable
      testID={`chip-${record.model}-${record.id}`}
      accessibilityRole={press ? "button" : "text"}
      accessibilityLabel={[record.type, label, record.code && record.name !== record.code ? record.name : "", record.status]
        .filter(Boolean)
        .join(", ")}
      accessibilityState={{ disabled: disabled || !press }}
      disabled={disabled || !press}
      style={({ pressed }) => [styles.chip, faded && styles.faded, pressed && styles.pressed]}
      onPress={press}
    >
      <Icon name={recordIcon(record.model)} size={14} color={colors.primary} />
      <Text style={styles.label} numberOfLines={1}>
        {label}
      </Text>
      {!!record.status && (
        <Text style={styles.status} numberOfLines={1}>
          {record.status}
        </Text>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  chip: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: space.xs,
    maxWidth: 260,
    minHeight: 28,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.accentSoft,
    paddingHorizontal: space.sm,
  },
  faded: { opacity: 0.45 },
  pressed: { backgroundColor: colors.primaryLight },
  label: { flexShrink: 1, fontSize: fontSize.sm, fontWeight: "600", color: colors.primary },
  status: {
    fontSize: fontSize.xs,
    color: colors.textSecondary,
    backgroundColor: colors.surface,
    borderRadius: radius.pill,
    paddingHorizontal: 6,
    overflow: "hidden",
  },
});
