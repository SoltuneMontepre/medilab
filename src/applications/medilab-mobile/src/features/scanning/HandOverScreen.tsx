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
import { Pills } from "../shared/Pills";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";

/** The departments that test every scanned sample and do not have any of them yet. */
function sharedDepartments(samples: Sample[]): HandoverDepartment[] {
  if (!samples.length) {
    return [];
  }
  return samples[0].handover_departments.filter((department) =>
    samples.every((sample) => sample.handover_departments.some((other) => other.id === department.id)),
  );
}

/** Sample delivery staff scan the labels of received samples, choose one of the departments that test them all and
 * confirm: each sample gets a handover to that department, delivering until the department scans its label. */
export function HandOverScreen() {
  const t = useT();
  const { call } = useSession();
  const [permission, requestPermission] = useCameraPermissions();
  const [focused, setFocused] = useState(false);
  const [typed, setTyped] = useState("");
  const [samples, setSamples] = useState<Sample[]>([]);
  const [department, setDepartment] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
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
    if (!label || samples.some((sample) => sample.code === label)) {
      return;
    }
    setNotice(null);
    void run(async () => {
      const sample = await call<Sample>(`/samples/lookup?code=${encodeURIComponent(label)}`);
      if (!sample) {
        return;
      }
      if (!sample.label_printed) {
        setNotice(t("handOver.unlabelled", { code: sample.code }));
        return;
      }
      if (!sample.handover_departments.length) {
        setNotice(t("handOver.nowhere", { code: sample.code }));
        return;
      }
      setSamples((current) => (current.some((each) => each.id === sample.id) ? current : [...current, sample]));
      setNotice(t("handOver.added", { code: sample.code }));
      setTyped("");
    });
  }

  function scan({ data }: BarcodeScanningResult) {
    if (data !== scanned.current) {
      scanned.current = data;
      add(data);
    }
  }

  const departments = sharedDepartments(samples);
  const chosen = departments.find((each) => String(each.id) === department) ?? null;

  function handOver() {
    if (!chosen) {
      return;
    }
    setConfirming(false);
    void run(async () => {
      await call("/sample-handovers", {
        method: "POST",
        body: { sample_ids: samples.map((sample) => sample.id), department_id: chosen.id },
      });
      setNotice(t("handOver.done", { count: samples.length, department: chosen.name }));
      setSamples([]);
      setDepartment(null);
      scanned.current = null;
    });
  }

  return (
    <Screen
      title={t("handOver.title")}
      footer={
        <ActionBar
          actions={[
            {
              key: "hand-over",
              label: t("handOver.confirm"),
              tone: "primary",
              icon: "truck-delivery-outline",
              disabled: busy || !chosen,
              testID: "hand-over",
              onPress: () => setConfirming(true),
            },
          ]}
        >
          <ActionProblem problem={problem?.load ?? null} gone={t("scan.notFound", { code: typed.trim() })} onRetry={() => problem?.retry()} />
        </ActionBar>
      }
    >
      <Text style={shared.detail}>{t("handOver.hint")}</Text>
      {permission?.granted && (
        <View style={styles.camera}>
          {focused && (
            <CameraView
              style={StyleSheet.absoluteFill}
              facing="back"
              barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
              onBarcodeScanned={scan}
            />
          )}
        </View>
      )}
      <CameraPermission permission={permission} needed={t("scan.cameraNeeded")} onAllow={requestPermission} />
      {!!notice && (
        <Text accessibilityRole="alert" style={shared.detail} testID="hand-over-notice">
          {notice}
        </Text>
      )}
      <Sheet title={t("handOver.samples")}>
        {!samples.length && <Text style={shared.detail}>{t("handOver.none")}</Text>}
        {samples.map((sample) => (
          <View key={sample.id} style={styles.row}>
            <View style={styles.rowText}>
              <Text style={shared.label}>{sample.code}</Text>
              <Text style={shared.detail}>{[sample.sample_type, sample.status].filter(Boolean).join(" · ")}</Text>
            </View>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t("handOver.remove", { code: sample.code })}
              testID={`hand-over-remove-${sample.id}`}
              style={styles.remove}
              onPress={() => setSamples((current) => current.filter((each) => each.id !== sample.id))}
            >
              <Icon name="close" />
            </Pressable>
          </View>
        ))}
      </Sheet>
      {samples.length > 0 && (
        <Sheet title={t("handOver.department")}>
          {departments.length ? (
            <Pills
              options={departments.map((each) => ({ value: String(each.id), label: each.name }))}
              chosen={department}
              onChoose={setDepartment}
              testID="hand-over-department"
            />
          ) : (
            <Text accessibilityRole="alert" style={shared.error}>
              {t("handOver.noDepartment")}
            </Text>
          )}
        </Sheet>
      )}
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
      <BottomSheet visible={confirming && !!chosen} title={t("handOver.confirm")} onClose={() => setConfirming(false)}>
        <Text style={shared.text}>
          {t("handOver.confirmText", { count: samples.length, department: chosen?.name ?? "" })}
        </Text>
        <Button label={t("handOver.confirm")} icon="check" tone="success" disabled={busy} onPress={handOver} testID="hand-over-confirm" />
        <Button label={t("handover.cancel")} onPress={() => setConfirming(false)} />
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
