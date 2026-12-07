import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { StyleSheet, Text, TextInput, View } from "react-native";

import type { ExpectedSamplingGroup, HandoverRecord, PackagingType, PhysicalState, SampleAtSite, SampleCondition } from "../../api";
import type { MessageKey } from "../../i18n";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { LoadNotice } from "../connection/LoadNotice";
import { samplePath } from "../documents/documentPath";
import { ActionBar } from "../shared/ActionBar";
import { Dropdown } from "../shared/Dropdown";
import { LinkRow } from "../shared/LinkRow";
import { Pills } from "../shared/Pills";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";

const STATES: PhysicalState[] = ["solid", "liquid", "gas", "semi_solid"];
const CONDITIONS: SampleCondition[] = ["good", "unusable", "insufficient"];

interface Entry {
  state: PhysicalState | null;
  count: string;
  packaging: number | null;
  condition: SampleCondition | null;
  note: string;
}

/** What sample delivery staff record of one sample at the customer's site: its physical state, the physical samples
 * handed over, the packaging they come in, chosen from the list, and its condition with a note, beside the containers
 * and amounts expected, which they only read. It fills the sample's line of the collection's draft handover record,
 * which the customer then reads and signs. */
export function SampleAtSiteScreen() {
  const t = useT();
  const { call } = useSession();
  const { id, sampleId, code } = useLocalSearchParams<{ id: string; sampleId: string; code?: string }>();
  const { load, reload } = useRecord<HandoverRecord>(`/handover-records/${encodeURIComponent(id)}`);
  const packagingTypes = useRecord<{ packaging_types: PackagingType[] }>("/packaging-types");
  const { problem, busy, run } = useAction();
  const [edits, setEdits] = useState<Partial<Entry>>({});
  const [invalid, setInvalid] = useState<MessageKey | null>(null);

  const record = load.state === "ready" ? load.value : null;
  const line = record?.samples.find((sample) => sample.sample_id === Number(sampleId));
  const offered = packagingTypes.load.state === "ready" ? packagingTypes.load.value.packaging_types : [];
  // What was recorded before fills the form, so a second visit changes it rather than starting again.
  const { state, count, packaging, condition, note }: Entry = {
    state: line?.physical_state_code ?? null,
    count: line ? String(line.actual_count) : "",
    packaging: line?.packaging_type_id ?? null,
    condition: line?.condition_code ?? null,
    note: line?.condition_note ?? "",
    ...edits,
  };
  const edit = (values: Partial<Entry>) => setEdits((current) => ({ ...current, ...values }));

  function save() {
    if (!count.trim() || !packaging || !condition) {
      setInvalid("site.missing");
      return;
    }
    if (condition !== "good" && !note.trim()) {
      setInvalid("site.noteNeeded");
      return;
    }
    const actual = Number(count);
    if (!(Number.isInteger(actual) && actual > 0)) {
      setInvalid("site.invalidCount");
      return;
    }
    setInvalid(null);
    const body: SampleAtSite = {
      physical_state: state,
      actual_count: actual,
      packaging_type_id: packaging,
      condition,
      condition_note: note.trim() || null,
    };
    void run(async () => {
      await call<HandoverRecord>(`/handover-records/${encodeURIComponent(id)}/samples/${encodeURIComponent(sampleId)}`, {
        method: "PUT",
        body,
      });
      router.back();
    });
  }

  const title = line?.code || code || t("site.title");
  return (
    <Screen
      title={title}
      footer={
        record?.can_record && (
          <ActionBar
            actions={[
              { key: "save", label: t("site.save"), tone: "primary", icon: "content-save-outline", disabled: busy, testID: "site-save", onPress: save },
            ]}
          >
            {invalid && (
              <Text accessibilityRole="alert" style={shared.error}>
                {t(invalid)}
              </Text>
            )}
            <ActionProblem problem={problem?.load ?? null} gone={t("handover.gone")} onRetry={() => problem?.retry()} />
          </ActionBar>
        )
      }
    >
      <LoadNotice load={load} gone={t("handover.gone")} onRetry={reload} />
      <LoadNotice load={packagingTypes.load} gone={t("handover.gone")} onRetry={packagingTypes.reload} />
      {record && (
        <>
          {!!line?.expected_sampling.length && (
            <Sheet title={t("site.expected")}>
              {keyed(line.expected_sampling.map((group) => describe(group))).map(({ key, text }, index) => (
                <Text key={key} style={shared.text} testID={`site-expected-${index}`}>
                  {text}
                </Text>
              ))}
            </Sheet>
          )}
          <Sheet title={t("site.title")}>
            <View style={styles.field}>
              <Text style={shared.label}>{t("site.state")}</Text>
              <Pills
                options={STATES.map((value) => ({ value, label: t(`site.state.${value}` as MessageKey) }))}
                chosen={state}
                onChoose={(value) => edit({ state: value })}
                testID="site-state"
              />
            </View>
            <View style={styles.field}>
              <Text style={shared.label}>{t("site.actualCount")}</Text>
              <TextInput
                accessibilityLabel={t("site.actualCount")}
                style={shared.input}
                value={count}
                onChangeText={(value) => edit({ count: value })}
                keyboardType="number-pad"
                testID="site-count"
              />
            </View>
            <View style={styles.field}>
              <Text style={shared.label}>{t("site.packaging")}</Text>
              <Dropdown
                label={t("site.packaging")}
                options={offered.map((type) => ({ value: type.id, label: type.name }))}
                chosen={packaging}
                chosenLabel={line?.packaging_type}
                placeholder={t("site.choosePackaging")}
                onChoose={(value) => edit({ packaging: value })}
                testID="site-packaging"
              />
            </View>
            <View style={styles.field}>
              <Text style={shared.label}>{t("site.condition")}</Text>
              <Pills
                options={CONDITIONS.map((value) => ({ value, label: t(`site.condition.${value}` as MessageKey) }))}
                chosen={condition}
                onChoose={(value) => edit({ condition: value })}
                testID="site-condition"
              />
            </View>
            <View style={styles.field}>
              <Text style={shared.label}>{t("site.note")}</Text>
              <TextInput
                accessibilityLabel={t("site.note")}
                style={[shared.input, shared.multiline]}
                value={note}
                onChangeText={(value) => edit({ note: value })}
                multiline
                testID="site-note"
              />
            </View>
          </Sheet>
          <Sheet>
            <LinkRow
              icon="camera-outline"
              label={t("site.photos")}
              testID="site-photos"
              onPress={() => router.push(samplePath(Number(sampleId)))}
            />
          </Sheet>
        </>
      )}
    </Screen>
  );
}

/** A sampling group as one line, such as "500 mL · PET bottle". */
function describe(group: ExpectedSamplingGroup) {
  const amount = group.amount ? `${group.amount} ${group.unit}`.trim() : "";
  return [amount, group.container_type].filter(Boolean).join(" · ");
}

/** Each line with a key that stays the same while the list does: the line itself, and how many times it came before. */
function keyed(lines: string[]) {
  const seen = new Map<string, number>();
  return lines.map((text) => {
    const count = seen.get(text) ?? 0;
    seen.set(text, count + 1);
    return { key: `${text}#${count}`, text };
  });
}

const styles = StyleSheet.create({
  field: { gap: space.xs },
});
