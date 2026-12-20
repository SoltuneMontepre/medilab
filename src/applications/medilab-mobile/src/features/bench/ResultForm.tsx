import { useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import type { Conclusion, QuantitativeKind, Result, ResultNature } from "../../api";
import type { MessageKey } from "../../i18n";
import { useLocale, useT } from "../../locale";
import { styles as shared } from "../../styles";
import { colors, fontSize, radius, space } from "../../theme";
import { Button } from "../shared/Button";
import { limitText, suggestKind } from "./resultKind";
import { parseNumber, typedNumber } from "./resultNumber";

/** What the tester enters or changes: a number with the decimals typed and its kind, or a description, and the
 * conclusion. */
export interface ResultEntry {
  value?: number | null;
  decimals?: number;
  kind?: QuantitativeKind;
  value_text?: string;
  conclusion?: Conclusion | null;
}

const KINDS: { value: QuantitativeKind; label: MessageKey }[] = [
  { value: "measured", label: "result.kind.measured" },
  { value: "below_loq", label: "result.kind.belowLoq" },
  { value: "not_detected", label: "result.kind.notDetected" },
];

const CONCLUSIONS: { value: Conclusion; label: MessageKey }[] = [
  { value: "pass", label: "result.conclusion.pass" },
  { value: "fail", label: "result.conclusion.fail" },
  { value: "insufficient", label: "result.conclusion.insufficient" },
];

/** The result by the way's result type, as the web's result form takes it: a number in the unit of the way, whose kind
 * follows the LOD and LOQ and the tester may change, or a description; with its conclusion when the sample's
 * regulation is compared. */
export function ResultForm({
  unit,
  nature,
  lod,
  loq,
  comparisonRequested,
  result,
  busy,
  onSubmit,
  onCancel,
}: Readonly<{
  unit: string;
  nature: ResultNature;
  lod: number | null;
  loq: number | null;
  comparisonRequested: boolean;
  result?: Result;
  busy: boolean;
  onSubmit: (entry: ResultEntry) => void;
  onCancel?: () => void;
}>) {
  const t = useT();
  const locale = useLocale();
  const describing = nature === "descriptive" || result?.kind === "descriptive";
  const [number, setNumber] = useState(
    result?.value === null || result?.value === undefined ? "" : typedNumber(result.value, result.decimals),
  );
  const [kind, setKind] = useState<QuantitativeKind | null>(
    result?.kind && result.kind !== "descriptive" ? result.kind : null,
  );
  const [text, setText] = useState(result?.value_text ?? "");
  const [conclusion, setConclusion] = useState<Conclusion | null>(result?.conclusion ?? null);
  const [invalid, setInvalid] = useState<string | null>(null);
  const kinds = KINDS.filter((option) => option.value !== "below_loq" || loq !== null);

  function changeNumber(typed: string) {
    setNumber(typed);
    const parsed = parseNumber(typed);
    if (parsed) {
      setKind(suggestKind(parsed.value, lod, loq));
    }
  }

  function measurement(): ResultEntry | string {
    const parsed = number.trim() ? parseNumber(number) : null;
    if (number.trim() && !parsed) {
      return t("result.invalidNumber");
    }
    if (kind === "below_loq" || kind === "not_detected") {
      return parsed ? { value: parsed.value, decimals: parsed.decimals, kind } : { value: null, kind };
    }
    if (!parsed) {
      return t("result.missingResult");
    }
    return { value: parsed.value, decimals: parsed.decimals, kind: "measured" };
  }

  function entry(): ResultEntry | string {
    let entered: ResultEntry | string;
    if (describing) {
      entered = text.trim() ? { value_text: text.trim() } : t("result.missingText");
    } else {
      entered = measurement();
    }
    if (typeof entered === "string" || !comparisonRequested) {
      return entered;
    }
    return conclusion ? { ...entered, conclusion } : t("result.missingConclusion");
  }

  function submit() {
    const entered = entry();
    if (typeof entered === "string") {
      setInvalid(entered);
      return;
    }
    setInvalid(null);
    onSubmit(entered);
  }

  function printed(): string | null {
    if (kind === "below_loq" && loq !== null) {
      return `< ${limitText(loq, unit, locale)}`;
    }
    if (kind === "not_detected") {
      return lod === null
        ? t("result.notDetectedText")
        : t("result.notDetectedLodText", { lod: limitText(lod, unit, locale) });
    }
    return null;
  }

  const printedText = describing ? null : printed();
  return (
    <View style={styles.form}>
      {describing ? (
        <View style={styles.field}>
          <Text style={shared.label}>{t("result.description")}</Text>
          <TextInput
            accessibilityLabel={t("result.description")}
            testID="result-description"
            placeholder={t("result.descriptionHint")}
            placeholderTextColor={colors.textMuted}
            style={shared.input}
            value={text}
            onChangeText={setText}
          />
        </View>
      ) : (
        <>
          <View style={styles.field}>
            <Text style={shared.label}>{t("result.value", { unit })}</Text>
            <TextInput
              accessibilityLabel={t("result.value", { unit })}
              testID="result-value"
              placeholder="0,000"
              placeholderTextColor={colors.textMuted}
              keyboardType="decimal-pad"
              style={[shared.input, styles.number]}
              value={number}
              onChangeText={changeNumber}
            />
          </View>
          <Choices options={kinds} chosen={kind} onChoose={setKind} />
          {printedText && (
            <Text style={shared.detail} testID="result-printed">
              {t("result.printed", { text: printedText })}
            </Text>
          )}
        </>
      )}
      {comparisonRequested && (
        <View style={styles.field}>
          <Text style={shared.label}>{t("result.conclusion")}</Text>
          {result?.limit_missing && <Text style={shared.detail}>{t("result.limitMissing")}</Text>}
          <Choices options={CONCLUSIONS} chosen={conclusion} onChoose={setConclusion} />
        </View>
      )}
      {invalid && (
        <Text accessibilityRole="alert" style={shared.error}>
          {invalid}
        </Text>
      )}
      <Button label={t("result.save")} icon="content-save-outline" onPress={submit} tone="primary" disabled={busy} testID="result-save" />
      {onCancel && <Button label={t("result.cancel")} onPress={onCancel} />}
    </View>
  );
}

function Choices<T extends string>({
  options,
  chosen,
  onChoose,
}: Readonly<{ options: { value: T; label: MessageKey }[]; chosen: T | null; onChoose: (value: T) => void }>) {
  const t = useT();
  return (
    <View style={styles.choices} accessibilityRole="radiogroup">
      {options.map(({ value, label }) => {
        const selected = chosen === value;
        return (
          <Pressable
            key={value}
            accessibilityRole="radio"
            accessibilityState={{ checked: selected }}
            testID={`choice-${value}`}
            style={[styles.choice, selected && styles.chosen]}
            onPress={() => onChoose(value)}
          >
            <Text style={[styles.choiceText, selected && styles.chosenText]}>{t(label)}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  form: { gap: space.lg },
  field: { gap: 6 },
  number: { fontSize: 22, fontWeight: "600" },
  choices: { flexDirection: "row", flexWrap: "wrap", gap: space.sm },
  choice: {
    minHeight: 40,
    justifyContent: "center",
    borderWidth: 1,
    borderColor: colors.borderStrong,
    borderRadius: radius.pill,
    paddingHorizontal: space.lg,
    backgroundColor: colors.surface,
  },
  chosen: { borderColor: colors.primary, backgroundColor: colors.primary },
  choiceText: { fontSize: fontSize.base, fontWeight: "500", color: colors.textSecondary },
  chosenText: { color: colors.textOnPrimary, fontWeight: "600" },
});
