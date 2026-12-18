import { router } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import type { AssistantRecord } from "../../api";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, layout, radius, space } from "../../theme";
import { Button } from "../shared/Button";
import { Icon, type IconName } from "../shared/Icon";
import { RecordChip } from "./RecordChip";
import { ReplyText } from "./ReplyText";
import { recordKey, type PersonMessage, type Question } from "./reducer";
import { recordPath } from "./records";
import { datePicks } from "./times";

/** An answer to a question: the words sent, the records they choose, and whether it is the main one, a choice of a
 * record, or a way to write the answer instead. */
export interface Answer {
  key: string;
  label: string;
  text: string;
  records: AssistantRecord[];
  record?: AssistantRecord;
  primary?: boolean;
  write?: boolean;
}

/** The answers of a question, as the web gives them: Yes and No, the records to choose from with None of these, the
 * values with Something else, or quick picks of a date to write. */
export function answersOf(question: Question, t: ReturnType<typeof useT>, language: string, now = new Date()): Answer[] {
  const { kind, records = [], options = [], value } = question;
  if (kind === "yes_no") {
    const record = records[0];
    return [
      {
        key: "yes",
        label: t("assistant.yes"),
        text: record ? record.name || record.code : t("assistant.yes"),
        records: record ? [record] : [],
        primary: true,
      },
      { key: "no", label: t("assistant.no"), text: t("assistant.no"), records: [] },
    ];
  }
  if (kind === "records") {
    return [
      ...records.map((record) => ({
        key: recordKey(record),
        label: record.name || record.code,
        text: record.name || record.code,
        records: [record],
        record,
      })),
      { key: "none", label: t("assistant.noneOfThese"), text: t("assistant.noneOfThese"), records: [] },
    ];
  }
  if (kind === "values") {
    return [
      ...options.map((option) => ({ key: option, label: option, text: option, records: [] })),
      { key: "else", label: t("assistant.somethingElse"), text: "", records: [], write: true },
    ];
  }
  if (value !== "date") {
    return [];
  }
  return datePicks(now).map(({ key, day }) => {
    const label = t(`assistant.${key}`);
    const date = day.toLocaleDateString(language, { day: "numeric", month: "short", year: "numeric" });
    return { key, label, text: `${label} (${date})`, records: [] };
  });
}

// Whether the person's answer was this one: the record they chose, or the words of the button.
function chosen(answer: Answer, given: PersonMessage | null): boolean {
  if (!given) {
    return false;
  }
  if (given.records.length) {
    return answer.records.length > 0 && given.records.some((record) => recordKey(record) === recordKey(answer.records[0]));
  }
  return Boolean(answer.text) && !answer.records.length && given.text === answer.text;
}

/** A question the assistant asks, with its answers. A tap sends the answer as the person's next message and the turn
 * goes on; Something else, or a value to write, puts the person in the message box. A question of several records has
 * a check mark on each row instead, those MediLab chose ticked at first, and Use these sends the ticked ones as one
 * message. The question is answered once: its answers turn off once the person answered or wrote something else, those
 * they chose marked. A record to choose has its own button to open its screen. */
export function QuestionBlock({
  question,
  open,
  given,
  onAnswer,
  onWrite,
}: Readonly<{
  question: Question;
  open: boolean;
  given: PersonMessage | null;
  onAnswer: (text: string, records: AssistantRecord[]) => void;
  onWrite: () => void;
}>) {
  const t = useT();
  const { language } = useSession();
  const answers = answersOf(question, t, language);
  const multiple = question.kind === "records" && question.multiple;
  const [ticked, setTicked] = useState(() => new Set(question.chosen.map(recordKey)));
  const tickedRecords = question.records.filter((record) => ticked.has(recordKey(record)));
  // Whether a choice shows its mark: the person's answer once answered, else, for several records, its tick.
  const marked = (answer: Answer) => (given || !multiple || !answer.record ? chosen(answer, given) : ticked.has(answer.key));
  const choose = (answer: Answer) => {
    if (answer.write) {
      onWrite();
    } else if (multiple && answer.record) {
      const key = answer.key;
      setTicked((before) => new Set(before.has(key) ? [...before].filter((found) => found !== key) : [...before, key]));
    } else {
      onAnswer(answer.text, answer.records);
    }
  };

  return (
    <View testID={`question-${question.id}`} style={styles.question}>
      {!!question.text && <ReplyText text={question.text} records={question.records} />}
      {question.kind === "yes_no" && question.records[0] && <RecordChip record={question.records[0]} />}
      {question.kind === "records" ? (
        <View style={styles.rows}>
          {answers.map((answer) =>
            answer.record ? (
              <ChoiceRow
                key={answer.key}
                record={answer.record}
                multiple={multiple}
                disabled={!open}
                picked={marked(answer)}
                onChoose={() => choose(answer)}
              />
            ) : (
              <Pressable
                key={answer.key}
                testID={`answer-${answer.key}`}
                accessibilityRole="button"
                accessibilityState={{ disabled: !open }}
                disabled={!open}
                onPress={() => choose(answer)}
                style={styles.none}
              >
                <Text style={[styles.noneText, !open && shared.disabled]}>{answer.label}</Text>
              </Pressable>
            ),
          )}
          {multiple && open && (
            <View style={styles.buttons}>
              <Button
                testID="answer-use"
                label={t("assistant.useThese")}
                tone="primary"
                compact
                disabled={!tickedRecords.length}
                onPress={() => onAnswer(tickedRecords.map((record) => record.name || record.code).join(", "), tickedRecords)}
              />
            </View>
          )}
        </View>
      ) : (
        answers.length > 0 && (
          <View style={styles.buttons}>
            {answers.map((answer) => (
              <Button
                key={answer.key}
                testID={`answer-${answer.key}`}
                label={chosen(answer, given) ? `✓ ${answer.label}` : answer.label}
                tone={answer.primary ? "primary" : "secondary"}
                compact
                disabled={!open}
                onPress={() => choose(answer)}
              />
            ))}
          </View>
        )
      )}
    </View>
  );
}

// A record to choose: the row answers with it, or ticks it in a question of several, and its icon opens its screen when
// the app has one.
function ChoiceRow({
  record,
  multiple,
  disabled,
  picked,
  onChoose,
}: Readonly<{ record: AssistantRecord; multiple: boolean; disabled: boolean; picked: boolean; onChoose: () => void }>) {
  const t = useT();
  const path = recordPath(record);
  const label = record.name || record.code;
  return (
    <View style={[styles.row, picked && styles.picked]}>
      <Pressable
        testID={`answer-${record.model}-${record.id}`}
        accessibilityRole={multiple ? "checkbox" : "radio"}
        accessibilityLabel={[label, record.code !== label ? record.code : "", record.status].filter(Boolean).join(", ")}
        accessibilityState={{ disabled, checked: picked }}
        disabled={disabled}
        style={({ pressed }) => [styles.choice, pressed && styles.pressed]}
        onPress={onChoose}
      >
        <Icon name={markIcon(multiple, picked)} size={20} color={colors.primary} />
        <View style={styles.choiceText}>
          <Text style={shared.label} numberOfLines={2}>
            {label}
          </Text>
          {!!(record.code && record.code !== label) && <Text style={shared.detail}>{record.code}</Text>}
        </View>
        {!!record.status && <Text style={shared.detail}>{record.status}</Text>}
      </Pressable>
      {path && (
        <Pressable
          testID={`open-${record.model}-${record.id}`}
          accessibilityRole="button"
          accessibilityLabel={t("assistant.open", { name: label })}
          hitSlop={4}
          style={({ pressed }) => [styles.open, pressed && styles.pressed]}
          onPress={() => router.push(path)}
        >
          <Icon name="open-in-new" size={20} color={colors.textSecondary} />
        </Pressable>
      )}
    </View>
  );
}

// The mark of a choice: a check mark in a question of several records, else a radio mark.
function markIcon(multiple: boolean, picked: boolean): IconName {
  if (multiple) {
    return picked ? "checkbox-marked" : "checkbox-blank-outline";
  }
  return picked ? "check-circle" : "circle-outline";
}

const styles = StyleSheet.create({
  question: { gap: space.sm },
  buttons: { flexDirection: "row", flexWrap: "wrap", gap: space.sm },
  rows: { gap: space.xs },
  row: {
    flexDirection: "row",
    alignItems: "center",
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.control,
    backgroundColor: colors.surface,
  },
  picked: { borderColor: colors.primary, backgroundColor: colors.primaryLight },
  choice: { flex: 1, flexDirection: "row", alignItems: "center", gap: space.sm, minHeight: layout.touch, padding: space.sm },
  choiceText: { flex: 1 },
  pressed: { backgroundColor: colors.primaryLight },
  open: { width: layout.touch, height: layout.touch, alignItems: "center", justifyContent: "center" },
  none: { minHeight: 40, justifyContent: "center", paddingHorizontal: space.sm },
  noneText: { fontSize: 15, color: colors.primary, fontWeight: "600" },
});
