import { StyleSheet, Text, View } from "react-native";

import { styles as shared } from "../../styles";
import { colors, radius, space } from "../../theme";
import { Icon } from "./Icon";

/** Why an action of the record cannot be taken now, on a soft blue band above its sheets. */
export function Notice({ text, testID }: Readonly<{ text: string; testID?: string }>) {
  return (
    <View style={styles.notice} accessibilityRole="alert" testID={testID}>
      <Icon name="information-outline" color={colors.accent} />
      <Text style={[shared.text, styles.text]}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  notice: {
    flexDirection: "row",
    alignItems: "center",
    gap: space.sm,
    padding: space.md,
    borderRadius: radius.surface,
    borderWidth: 1,
    borderColor: colors.accentLight,
    backgroundColor: colors.accentSoft,
  },
  text: { flex: 1 },
});
