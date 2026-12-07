import { CameraView, useCameraPermissions, type BarcodeScanningResult } from "expo-camera";
import { useFocusEffect } from "expo-router";
import { useCallback, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import type { HandoverDepartment, Sample } from "../../api";
import { useT } from "../../locale";
import { useAction } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, radius, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { ActionBar } from "../shared/ActionBar";
import { BottomSheet } from "../shared/BottomSheet";
import { Button } from "../shared/Button";
import { CameraPermission } from "../shared/CameraPermission";
import { Icon } from "../shared/Icon";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";

/** A scanned label: a portion's, which goes to the portion's department, or the sample's own, which goes to every
 * department that tests the sample and does not have it yet. */
interface Item {
  code: string;
  sample: Sample;
}

/** A department and the scanned labels it can still receive. */
interface Group {
  department: HandoverDepartment;
  items: Item[];
}

/** The departments the scanned labels can go to, in the order they were scanned, each with its labels. */
function byDepartment(items: Item[]): Group[] {
  const groups = new Map<number, Group>();
  for (const item of items) {
    for (const department of item.sample.handover_departments) {
      const group = groups.get(department.id) ?? { department, items: [] };
      group.items.push(item);
      groups.set(department.id, group);
    }
  }
  return [...groups.values()];
}

/** How many samples the labels are of: two portions of one sample are one sample. */
function sampleCount(items: Item[]): number {
  return new Set(items.map((item) => item.sample.id)).size;
}

/** The label once handed over to the department, with the departments MediLab says are left for its sample, or null
 * when none is: a portion goes to its department only. */
function handedOver(item: Item, department: number, answered: Map<number, Sample>): Item | null {
  if (item.sample.portion) {
    return null;
  }
  const sample = answered.get(item.sample.id) ?? {
    ...item.sample,
    handover_departments: item.sample.handover_departments.filter((each) => each.id !== department),
  };
  return sample.handover_departments.length ? { ...item, sample } : null;
}

/** Sample delivery staff scan the labels of received samples and their portions, which the screen groups by the
 * department each can go to, and hand each group over: each sample gets a handover to that department, delivering until
 * the department scans its label. */
export function HandOverScreen() {
  const t = useT();
  const { call } = useSession();
  const [permission, requestPermission] = useCameraPermissions();
  const [focused, setFocused] = useState(false);
  const [typed, setTyped] = useState("");
  const [items, setItems] = useState<Item[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);
  const { problem, busy, run } = useAction();
  const scanned = useRef<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      scanned.current = null;
      setFocused(true);
      return () => setFocused(false);
    }, []),
  );

  function add(code: string) {
    const label = code.trim();
    if (!label || items.some((item) => item.code === label)) {
      return;
    }
    setNotice(null);
    void run(async () => {
      const sample = await call<Sample>(`/samples/lookup?code=${encodeURIComponent(label)}`);
      if (!sample) {
        return;
      }
      const scannedCode = sample.portion?.code ?? sample.code;
      if (!sample.label_printed) {
        setNotice(t("handOver.unlabelled", { code: sample.code }));
        return;
      }
      if (!sample.handover_departments.length) {
        setNotice(t("handOver.nowhere", { code: scannedCode }));
        return;
      }
      setItems((current) => (current.some((item) => item.code === scannedCode) ? current : [...current, { code: scannedCode, sample }]));
      setNotice(t("handOver.added", { code: scannedCode }));
      setTyped("");
    });
  }

  function scan({ data }: BarcodeScanningResult) {
    if (data !== scanned.current) {
      scanned.current = data;
      add(data);
    }
  }

  const groups = byDepartment(items);
  const chosen = groups.find((group) => group.department.id === confirming) ?? null;
  const chosenCount = chosen ? sampleCount(chosen.items) : 0;

  function handOver({ department, items: handed }: Group) {
    setConfirming(null);
    void run(async () => {
      const answer = await call<{ samples: Sample[] }>("/sample-handovers", {
        method: "POST",
        body: { department_id: department.id, codes: handed.map((item) => item.code) },
      });
      const answered = new Map((answer?.samples ?? []).map((sample) => [sample.id, sample]));
      const codes = new Set(handed.map((item) => item.code));
      const finished = handed.filter((item) => !item.sample.portion && !handedOver(item, department.id, answered));
      setItems((current) => current.flatMap((item) => (codes.has(item.code) ? (handedOver(item, department.id, answered) ?? []) : [item])));
      const count = sampleCount(handed);
      const done = t(count === 1 ? "handOver.doneOne" : "handOver.done", { count, department: department.name });
      setNotice(finished.length ? `${done} ${t("handOver.finished", { codes: finished.map((item) => item.code).join(", ") })}` : done);
      scanned.current = null;
    });
  }

  function remove(code: string) {
    setItems((current) => current.filter((each) => each.code !== code));
  }

  return (
    <Screen
      title={t("handOver.title")}
      footer={
        problem && (
          <ActionBar actions={[]}>
            <ActionProblem problem={problem.load} gone={t("scan.notFound", { code: typed.trim() })} onRetry={problem.retry} />
          </ActionBar>
        )
      }
    >
      <Text style={shared.detail}>{t("handOver.hint")}</Text>
      {permission?.granted && (
        <View style={styles.camera}>
          {focused && (
            <CameraView style={StyleSheet.absoluteFill} facing="back" barcodeScannerSettings={{ barcodeTypes: ["qr"] }} onBarcodeScanned={scan} />
          )}
        </View>
      )}
      <CameraPermission permission={permission} needed={t("scan.cameraNeeded")} onAllow={requestPermission} />
      {!!notice && (
        <Text accessibilityRole="alert" style={shared.detail} testID="hand-over-notice">
          {notice}
        </Text>
      )}
      {!groups.length && <Text style={shared.detail}>{t("handOver.none")}</Text>}
      {groups.map(({ department, items: listed }) => (
        <Sheet
          key={department.id}
          title={t("handOver.group", { department: department.name, count: listed.length })}
          testID={`hand-over-group-${department.id}`}
        >
          {listed.map((item) => {
            const others = item.sample.handover_departments.filter((each) => each.id !== department.id);
            return (
              <View key={item.code} style={styles.row}>
                <View style={styles.rowText}>
                  <Text style={[shared.label, styles.code]}>{item.code}</Text>
                  <Text style={shared.detail}>
                    {item.sample.portion
                      ? item.sample.portion.tests.join(", ")
                      : [item.sample.sample_type, item.sample.status].filter(Boolean).join(" · ")}
                  </Text>
                  {others.length > 0 && (
                    <Text style={shared.detail}>{t("handOver.also", { departments: others.map((each) => each.name).join(", ") })}</Text>
                  )}
                </View>
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={t("handOver.remove", { code: item.code })}
                  testID={`hand-over-remove-${department.id}-${item.code}`}
                  style={styles.remove}
                  onPress={() => remove(item.code)}
                >
                  <Icon name="close" />
                </Pressable>
              </View>
            );
          })}
          <Button
            label={t("handOver.handOver", { count: sampleCount(listed), department: department.name })}
            tone="primary"
            icon="truck-delivery-outline"
            disabled={busy}
            testID={`hand-over-${department.id}`}
            onPress={() => setConfirming(department.id)}
          />
        </Sheet>
      ))}
      <Sheet title={t("scan.code")}>
        <TextInput
          accessibilityLabel={t("scan.code")}
          testID="hand-over-code"
          placeholder={t("scan.code")}
          placeholderTextColor={colors.textMuted}
          autoCapitalize="characters"
          autoCorrect={false}
          returnKeyType="go"
          style={shared.input}
          value={typed}
          onChangeText={setTyped}
          onSubmitEditing={() => add(typed)}
        />
        <Button label={t("handOver.add")} icon="plus" testID="hand-over-add" disabled={busy} onPress={() => add(typed)} />
      </Sheet>
      <BottomSheet visible={!!chosen} title={t("handOver.confirm")} onClose={() => setConfirming(null)}>
        <Text style={shared.text}>
          {t(chosenCount === 1 ? "handOver.confirmTextOne" : "handOver.confirmText", {
            count: chosenCount,
            department: chosen?.department.name ?? "",
          })}
        </Text>
        <Button
          label={t("handOver.confirm")}
          icon="check"
          tone="success"
          disabled={busy}
          onPress={() => chosen && handOver(chosen)}
          testID="hand-over-confirm"
        />
        <Button label={t("handover.cancel")} onPress={() => setConfirming(null)} />
      </BottomSheet>
    </Screen>
  );
}

const styles = StyleSheet.create({
  camera: {
    aspectRatio: 1,
    borderRadius: radius.surface,
    overflow: "hidden",
    backgroundColor: colors.secondary,
  },
  row: { flexDirection: "row", alignItems: "center", gap: space.sm },
  rowText: { flex: 1, gap: 2 },
  code: { fontWeight: "700" },
  remove: {
    minWidth: 48,
    minHeight: 48,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.borderStrong,
  },
});
