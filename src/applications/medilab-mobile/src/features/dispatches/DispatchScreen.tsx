import { useLocalSearchParams } from "expo-router";
import { useState, type ReactNode } from "react";
import { Linking, StyleSheet, Text, TextInput, View } from "react-native";

import type { DispatchHandOver, SubcontractDispatch, SubcontractDispatchStatus } from "../../api";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { LoadNotice } from "../connection/LoadNotice";
import { ActionBar, type BarAction } from "../shared/ActionBar";
import type { BadgeTone } from "../shared/Badge";
import { BottomSheet } from "../shared/BottomSheet";
import { Button } from "../shared/Button";
import { type Fact as FactRow, Facts } from "../shared/Facts";
import { LinkRow } from "../shared/LinkRow";
import { Notice } from "../shared/Notice";
import { RecordHead } from "../shared/RecordHead";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";
import { Fact } from "../tasks/TaskRow";
import { formatDay, formatMoment } from "../tasks/taskText";

type Step = "reading" | "handingOver" | "failing";

const STATUS_TONES: Record<SubcontractDispatchStatus, BadgeTone> = {
  draft: "muted",
  sent: "info",
  received: "success",
  cancelled: "danger",
};

/** A dispatch of outsourced tests to a subcontractor, which its sample delivery staff hand over, themselves or to a
 * delivery service with its tracking number, and whose failed delivery they record with the reason. */
export function DispatchScreen() {
  const t = useT();
  const { call } = useSession();
  const { id } = useLocalSearchParams<{ id: string }>();
  const path = `/subcontract-dispatches/${encodeURIComponent(id)}`;
  const { load, setLoad, reload, refresh } = useRecord<SubcontractDispatch>(path);
  const { problem, busy, run } = useAction();
  const [step, setStep] = useState<Step>("reading");

  function send(suffix: string, body: object) {
    void run(async () => {
      const updated = await call<SubcontractDispatch>(path + suffix, { method: "POST", body });
      if (updated) {
        setLoad({ state: "ready", value: updated });
        setStep("reading");
      }
    });
  }

  const dispatch = load.state === "ready" ? load.value : null;
  // Only a problem of the last action shows above the buttons, so a dispatch without actions has no bar.
  const failure = problem && <ActionProblem problem={problem.load} gone={t("dispatch.gone")} onRetry={() => problem?.retry()} />;
  const actions: BarAction[] = [];
  if (dispatch?.actions.hand_over) {
    actions.push({
      key: "hand-over",
      label: t("dispatch.handOver"),
      tone: "primary",
      icon: "truck-delivery-outline",
      testID: "dispatch-hand-over",
      onPress: () => setStep("handingOver"),
    });
  }
  if (dispatch?.actions.report_failure) {
    actions.push({
      key: "delivery-failed",
      label: t("dispatch.deliveryFailed"),
      tone: "danger",
      icon: "truck-remove-outline",
      testID: "dispatch-delivery-failed",
      onPress: () => setStep("failing"),
    });
  }
  return (
    <Screen
      title={dispatch?.code ?? t("dispatch.title")}
      onRefresh={refresh}
      footer={dispatch && step === "reading" && <ActionBar actions={actions}>{failure}</ActionBar>}
    >
      <LoadNotice load={load} gone={t("dispatch.gone")} onRetry={reload} />
      {dispatch && (
        <>
          <Details dispatch={dispatch} />
          <HandingOver
            visible={step === "handingOver"}
            code={dispatch.code}
            busy={busy}
            failure={failure}
            onHandOver={(body) => send("/hand-over", body)}
            onCancel={() => setStep("reading")}
          />
          <Failing
            visible={step === "failing"}
            code={dispatch.code}
            busy={busy}
            failure={failure}
            onFail={(reason) => send("/delivery-failed", { reason })}
            onCancel={() => setStep("reading")}
          />
        </>
      )}
    </Screen>
  );
}

function Details({ dispatch }: Readonly<{ dispatch: SubcontractDispatch }>) {
  const t = useT();
  const { language } = useSession();
  const { subcontractor } = dispatch;
  const day = (value: string | null) => (value ? formatDay(value, language) : null);
  // A draft dispatch has none of these yet, and its sheet is left out.
  const info: FactRow[] = [
    ["dispatch.deliveryService", dispatch.delivery_service],
    ["dispatch.trackingNumber", dispatch.tracking_number],
    ["dispatch.sentDate", day(dispatch.sent_date)],
    ["dispatch.expectedDate", day(dispatch.expected_date)],
    ["dispatch.receivedDate", day(dispatch.received_date)],
    ["dispatch.failureReason", dispatch.failure_reason],
    ["dispatch.note", dispatch.note],
  ];
  return (
    <>
      <RecordHead title={dispatch.code} status={{ label: dispatch.status_label, tone: STATUS_TONES[dispatch.status] ?? "muted" }}>
        {!!dispatch.courier && <Fact icon="account-outline" text={dispatch.courier} />}
      </RecordHead>
      {!!dispatch.hand_over_refusal && <Notice text={dispatch.hand_over_refusal} testID="dispatch-hand-over-refusal" />}
      <Sheet title={subcontractor.name || t("dispatch.subcontractor")}>
        <Facts
          facts={[
            ["dispatch.address", subcontractor.address],
            ["dispatch.contact", subcontractor.contact],
          ]}
        />
        {!!subcontractor.phone && (
          <LinkRow
            icon="phone-outline"
            label={t("dispatch.call", { phone: subcontractor.phone })}
            testID="dispatch-call"
            onPress={() => Linking.openURL(`tel:${subcontractor.phone}`)}
          />
        )}
      </Sheet>
      {info.some(([, value]) => value) && (
        <Sheet title={t("task.info")}>
          <Facts facts={info} />
        </Sheet>
      )}
      {dispatch.samples.length > 0 && (
        <Sheet title={t("dispatch.samples")}>
          {dispatch.samples.map((sample, index) => (
            <View key={sample.id} style={[styles.sample, index > 0 && styles.divided]} testID={`dispatch-sample-${sample.id}`}>
              <Text style={shared.label}>{[sample.code, sample.sample_type].filter(Boolean).join(" – ")}</Text>
              {sample.tests.map((test) => (
                <Text key={test.id} style={shared.detail}>
                  {[
                    test.parameter,
                    test.method,
                    test.due_date ? t("dispatch.testDue", { date: formatMoment(test.due_date, language) }) : "",
                    test.status_label,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </Text>
              ))}
            </View>
          ))}
        </Sheet>
      )}
    </>
  );
}

/** The hand over: the person carries the samples, or names the delivery service and the tracking number it gave. */
function HandingOver({
  visible,
  code,
  busy,
  failure,
  onHandOver,
  onCancel,
}: Readonly<{
  visible: boolean;
  code: string;
  busy: boolean;
  failure: ReactNode;
  onHandOver: (body: DispatchHandOver) => void;
  onCancel: () => void;
}>) {
  const t = useT();
  const [service, setService] = useState("");
  const [tracking, setTracking] = useState("");
  const missingTracking = !!service.trim() && !tracking.trim();

  function handOver() {
    const body: DispatchHandOver = {};
    if (service.trim()) {
      body.delivery_service = service.trim();
      body.tracking_number = tracking.trim();
    }
    onHandOver(body);
  }

  return (
    <BottomSheet visible={visible} title={t("dispatch.handOver")} onClose={onCancel}>
      <Text style={shared.text}>{t("dispatch.handOverConfirm", { code })}</Text>
      <View style={styles.field}>
        <Text style={shared.label}>{t("dispatch.deliveryService")}</Text>
        <TextInput
          accessibilityLabel={t("dispatch.deliveryService")}
          testID="dispatch-delivery-service"
          style={shared.input}
          value={service}
          onChangeText={setService}
        />
        <Text style={shared.detail}>{t("dispatch.handOverHint")}</Text>
      </View>
      {!!service.trim() && (
        <View style={styles.field}>
          <Text style={shared.label}>{t("dispatch.trackingNumber")}</Text>
          <TextInput
            accessibilityLabel={t("dispatch.trackingNumber")}
            testID="dispatch-tracking-number"
            style={shared.input}
            value={tracking}
            onChangeText={setTracking}
            autoCapitalize="characters"
          />
          {missingTracking && (
            <Text style={shared.error} testID="dispatch-tracking-required">
              {t("dispatch.trackingRequired")}
            </Text>
          )}
        </View>
      )}
      {failure}
      <Button
        label={t("dispatch.confirmHandOver")}
        icon="truck-delivery-outline"
        tone="primary"
        disabled={busy || missingTracking}
        testID="dispatch-confirm-hand-over"
        onPress={handOver}
      />
      <Button label={t("result.cancel")} onPress={onCancel} />
    </BottomSheet>
  );
}

/** The failed delivery, which cancels the dispatch with its reason. */
function Failing({
  visible,
  code,
  busy,
  failure,
  onFail,
  onCancel,
}: Readonly<{
  visible: boolean;
  code: string;
  busy: boolean;
  failure: ReactNode;
  onFail: (reason: string) => void;
  onCancel: () => void;
}>) {
  const t = useT();
  const [reason, setReason] = useState("");
  return (
    <BottomSheet visible={visible} title={t("dispatch.deliveryFailed")} onClose={onCancel}>
      <Text style={shared.text}>{t("dispatch.failedConfirm", { code })}</Text>
      <View style={styles.field}>
        <Text style={shared.label}>{t("dispatch.failureReason")}</Text>
        <TextInput
          accessibilityLabel={t("dispatch.failureReason")}
          testID="dispatch-failure-reason"
          style={[shared.input, shared.multiline]}
          value={reason}
          onChangeText={setReason}
          multiline
        />
      </View>
      {failure}
      <Button
        label={t("dispatch.confirmFailed")}
        icon="truck-remove-outline"
        tone="danger"
        disabled={busy || !reason.trim()}
        testID="dispatch-confirm-failed"
        onPress={() => onFail(reason.trim())}
      />
      <Button label={t("result.cancel")} onPress={onCancel} />
    </BottomSheet>
  );
}

const styles = StyleSheet.create({
  field: { gap: 6 },
  sample: { gap: 2, paddingVertical: space.xs },
  divided: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border, paddingTop: space.sm },
});
