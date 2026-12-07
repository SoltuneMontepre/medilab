import { useState } from "react";
import { Pressable, StyleSheet, Text } from "react-native";

import { styles as shared } from "../../styles";
import { colors, layout, radius, space } from "../../theme";
import { BottomSheet } from "./BottomSheet";
import { Icon } from "./Icon";

/** A field that takes one value from a list: it shows the chosen one, or what it holds when the list no longer offers
 * it, and opens the list in a sheet from the bottom. */
export function Dropdown<T extends string | number>({
  label,
  options,
  chosen,
  chosenLabel,
  placeholder,
  onChoose,
  testID,
}: Readonly<{
  label: string;
  options: { value: T; label: string }[];
  chosen: T | null;
  chosenLabel?: string;
  placeholder: string;
  onChoose: (value: T) => void;
  testID: string;
}>) {
  const [open, setOpen] = useState(false);
  const shown = options.find((option) => option.value === chosen)?.label || (chosen === null ? "" : chosenLabel || "");
  return (
    <>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label}
        accessibilityValue={{ text: shown || placeholder }}
        testID={testID}
        style={[shared.input, styles.field]}
        onPress={() => setOpen(true)}
      >
        <Text style={[styles.value, !shown && styles.placeholder]}>{shown || placeholder}</Text>
        <Icon name="chevron-down" size={22} color={colors.textMuted} />
      </Pressable>
      <BottomSheet visible={open} title={label} onClose={() => setOpen(false)} testID={`${testID}-list`}>
        {options.map((option) => {
          const picked = option.value === chosen;
          return (
            <Pressable
              key={String(option.value)}
              accessibilityRole="radio"
              accessibilityLabel={option.label}
              accessibilityState={{ checked: picked }}
              testID={`${testID}-${option.value}`}
              style={[styles.option, picked && styles.picked]}
              onPress={() => {
                onChoose(option.value);
                setOpen(false);
              }}
            >
              <Text style={[shared.label, styles.optionName]}>{option.label}</Text>
              <Icon
                name={picked ? "radiobox-marked" : "radiobox-blank"}
                color={picked ? colors.primary : colors.borderControl}
              />
            </Pressable>
          );
        })}
      </BottomSheet>
    </>
  );
}

const styles = StyleSheet.create({
  field: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: space.sm },
  value: { flex: 1, fontSize: 15, color: colors.text },
  placeholder: { color: colors.textMuted },
  option: {
    minHeight: layout.touch,
    flexDirection: "row",
    alignItems: "center",
    gap: space.md,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.control,
    paddingHorizontal: space.md,
    paddingVertical: space.sm,
  },
  picked: { borderColor: colors.primary, backgroundColor: colors.primaryLight },
  optionName: { flex: 1 },
});
