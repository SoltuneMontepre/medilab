import { router } from "expo-router";
import { Platform, StyleSheet, Text, View } from "react-native";

import type { AssistantRecord } from "../../api";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, fontSize, space } from "../../theme";
import { recordPath } from "./records";
import { linesOf, type Run } from "./text";

/** A text of a reply, its Markdown shown as headings, lists and bold words, and the records it names, of those the
 * conversation's answers gave, as links to their screens, or in bold where the app has none. */
export function ReplyText({ text, records }: Readonly<{ text: string; records: AssistantRecord[] }>) {
  const { language } = useSession();
  return (
    <View style={styles.text}>
      {linesOf(text, records, language).map((line, index) =>
        line.kind === "gap" ? (
          <View key={index} style={styles.gap} />
        ) : (
          <View key={index} style={line.kind === "item" && styles.item}>
            {line.mark && <Text style={[shared.text, styles.mark]}>{line.mark}</Text>}
            <Text style={[shared.text, styles.line, line.kind === "heading" && styles.heading]}>
              {line.runs.map((run, place) => (
                <RunText key={place} run={run} />
              ))}
            </Text>
          </View>
        ),
      )}
    </View>
  );
}

function RunText({ run }: Readonly<{ run: Run }>) {
  if ("record" in run) {
    const path = recordPath(run.record);
    return (
      <Text
        testID={`named-${run.record.model}-${run.record.id}`}
        accessibilityRole={path ? "link" : "text"}
        style={[styles.record, path && styles.link]}
        onPress={path ? () => router.push(path) : undefined}
      >
        {run.text}
      </Text>
    );
  }
  return <Text style={[run.bold && styles.bold, run.code && styles.code]}>{run.text}</Text>;
}

const styles = StyleSheet.create({
  text: { gap: 2 },
  gap: { height: space.sm },
  item: { flexDirection: "row", gap: space.xs, paddingLeft: space.xs },
  mark: { minWidth: 14, color: colors.textMuted },
  line: { flexShrink: 1 },
  heading: { fontSize: fontSize.md, fontWeight: "700" },
  bold: { fontWeight: "700" },
  code: { fontFamily: Platform.OS === "ios" ? "Menlo" : "monospace", fontSize: fontSize.sm },
  record: { fontWeight: "600", color: colors.primary },
  link: { textDecorationLine: "underline" },
});
