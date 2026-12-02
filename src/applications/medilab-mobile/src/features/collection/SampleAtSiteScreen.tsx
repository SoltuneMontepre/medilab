import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { StyleSheet, Text, TextInput, View } from "react-native";

import type { HandoverRecord, PhysicalState, SampleAtSite, SampleCondition } from "../../api";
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
import { LinkRow } from "../shared/LinkRow";
import { Pills } from "../shared/Pills";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";

const STATES: PhysicalState[] = ["solid", "liquid", "gas", "semi_solid"];
const CONDITIONS: SampleCondition[] = ["good", "unusable", "insufficient"];

interface Entry {
  state: PhysicalState | null;
  quantity: string;
  count: string;
  condition: SampleCondition | null;
  note: string;
  excess: string;
}

/** What sample delivery staff record of one sample at the customer's site: its physical state, the amount, its
 * condition with a note, the physical samples handed over and any excess material. It fills the sample's line of the
 * collection's draft handover record, which the customer then reads and signs. */
export function SampleAtSiteScreen() {
  const t = useT();
  const { call } = useSession();
  const { id, sampleId, code } = useLocalSearchParams<{ id: string; sampleId: string; code?: string }>();
  const { load, reload } = useRecord<HandoverRecord>(`/handover-records/${encodeURIComponent(id)}`);
  const { problem, busy, run } = useAction();
  const [edits, setEdits] = useState<Partial<Entry>>({});
  const [invalid, setInvalid] = useState<MessageKey | null>(null);

  const record = load.state === "ready" ? load.value : null;
  const line = record?.samples.find((sample) => sample.sample_id === Number(sampleId));
  // What was recorded before fills the form, so a second visit changes it rather than starting again.
  const { state, quantity, count, condition, note, excess }: Entry = {
    state: line?.physical_state_code ?? null,
    quantity: line?.quantity ?? "",
    count: line ? String(line.actual_count) : "",
    condition: line?.condition_code ?? null,
    note: line?.condition_note ?? "",
    excess: line?.excess_material ?? "",
    ...edits,
  };
  const edit = (values: Partial<Entry>) => setEdits((current) => ({ ...current, ...values }));

  function save() {
    if (!quantity.trim() || !condition) {
      setInvalid("site.missing");
      return;
    }
    if (condition !== "good" && !note.trim()) {
      setInvalid("site.noteNeeded");
      return;
    }
    const actual = count.trim() ? Number(count) : undefined;
    if (actual !== undefined && !(Number.isInteger(actual) && actual > 0)) {
      setInvalid("site.invalidCount");
      return;
    }
    setInvalid(null);
    const body: SampleAtSite = {
      physical_state: state,
      quantity: quantity.trim(),
      condition,
      condition_note: note.trim() || null,
      excess_material: excess.trim() || null,
      ...(actual === undefined ? {} : { actual_count: actual }),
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
      {record && (
        <>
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
              <Text style={shared.label}>{t("site.quantity")}</Text>
              <TextInput accessibilityLabel={t("site.quantity")} style={shared.input} value={quantity} onChangeText={(value) => edit({ quantity: value })} testID="site-quantity" />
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
            <View style={styles.field}>
              <Text style={shared.label}>{t("site.excess")}</Text>
              <TextInput accessibilityLabel={t("site.excess")} style={shared.input} value={excess} onChangeText={(value) => edit({ excess: value })} testID="site-excess" />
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

const styles = StyleSheet.create({
  field: { gap: space.xs },
});
