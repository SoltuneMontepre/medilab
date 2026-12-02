import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, fontSize, radius, space } from "../../theme";

/** Values a field takes in one tap, as pills of which one at most is chosen. */
export function Pills<T extends string>({
  options,
  chosen,
  onChoose,
  testID,
}: Readonly<{
  options: { value: T; label: string }[];
  chosen: T | null;
  onChoose: (value: T) => void;
  testID: string;
}>) {
  return (
    <View style={styles.pills} accessibilityRole="radiogroup">
      {options.map(({ value, label }) => {
        const picked = value === chosen;
        return (
          <Pressable
            key={value}
            accessibilityRole="radio"
            accessibilityState={{ checked: picked }}
            accessibilityLabel={label}
            testID={`${testID}-${value}`}
            hitSlop={6}
            style={[styles.pill, picked && styles.picked]}
            onPress={() => onChoose(value)}
          >
            <Text style={[styles.text, picked && styles.pickedText]}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  pills: { flexDirection: "row", flexWrap: "wrap", gap: space.sm },
  pill: {
    minHeight: 48,
    justifyContent: "center",
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    paddingHorizontal: space.md,
  },
  picked: { backgroundColor: colors.primary, borderColor: colors.primary },
  text: { fontSize: fontSize.base, color: colors.textSecondary },
  pickedText: { color: colors.textOnPrimary, fontWeight: "600" },
});
