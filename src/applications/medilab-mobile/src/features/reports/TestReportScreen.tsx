import { router, useLocalSearchParams } from "expo-router";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { AppState, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import type {
  Call,
  CheckedTestReport,
  SignedTestReport,
  SmartcaTransaction,
  TestReport,
  TestReportResult,
} from "../../api";
import type { Translate } from "../../i18n";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, layout, radius, space } from "../../theme";
import { resultTone } from "../bench/resultText";
import { ActionProblem } from "../connection/ActionProblem";
import { LoadNotice } from "../connection/LoadNotice";
import { reportDeliveryPath, resultPath, testRequestPath } from "../documents/documentPath";
import { ActionBar, type BarAction } from "../shared/ActionBar";
import { Badge } from "../shared/Badge";
import { BottomSheet } from "../shared/BottomSheet";
import { Button } from "../shared/Button";
import { Facts, type Fact as FactRow } from "../shared/Facts";
import { Icon } from "../shared/Icon";
import { LinkRow } from "../shared/LinkRow";
import { RecordHead } from "../shared/RecordHead";
import { AskAssistant } from "../assistant/AskAssistant";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";
import { needsSigningCode, useSigningCode } from "../signature/SigningCode";
import { Fact } from "../tasks/TaskRow";
import { formatMoment } from "../tasks/taskText";
import { openReportPdf } from "./openPdf";
import { reportTone } from "./reportText";
import { openSmartca } from "./smartca";
import { smartcaActions, SmartcaOutcome, SmartcaWaiting } from "./SmartcaSigning";

type Step = "reading" | "signing" | "rejecting";

/** A test report on Medilab Mobile: viewing its PDF and printed results, signing it with a deliberate confirmation, or
 * rejecting it with a reason and the printed results to check again. A signing the holder confirms in the VNPT SmartCA
 * app opens that app on its transaction, and MediLab checks it when the person comes back. */
export function TestReportScreen() {
  const t = useT();
  const { call, source, language } = useSession();
  const { id } = useLocalSearchParams<{ id: string }>();
  const path = `/test-reports/${encodeURIComponent(id)}`;
  const { load, setLoad, reload, refresh } = useRecord<TestReport>(path);
  const { problem, busy, run } = useAction();
  const code = useSigningCode();
  const [step, setStep] = useState<Step>("reading");
  const [smartca, setSmartca] = useState<SmartcaTransaction | null>(null);
  const [missing, setMissing] = useState(false);
  const [expired, setExpired] = useState(false);
  const [checked, setChecked] = useState<CheckedTestReport["digital_signing"] | null>(null);

  async function handOver(transaction: SmartcaTransaction) {
    setMissing(!(await openSmartca(transaction)));
  }

  const check = useCallback(() => {
    void run(async () => {
      const updated = await call<CheckedTestReport>(`${path}/digital-signing`, { method: "POST" });
      if (updated) {
        setLoad({ state: "ready", value: updated });
        setChecked(updated.digital_signing);
        if (updated.digital_signing.state !== "waiting") {
          setSmartca(null);
        }
      }
    });
  }, [call, path, run, setLoad]);

  useEffect(() => {
    if (!smartca) {
      return;
    }
    const foreground = AppState.addEventListener("change", (state) => state === "active" && check());
    const expiry = setTimeout(
      () => {
        setExpired(true);
        check();
      },
      Math.max(Date.parse(smartca.expires_at) - Date.now(), 0),
    );
    return () => {
      foreground.remove();
      clearTimeout(expiry);
    };
  }, [smartca, check]);

  function act(suffix: string, request: Omit<Call, "key">) {
    void run(async () => {
      try {
        const updated = await call<SignedTestReport>(path + suffix, request);
        if (updated) {
          setLoad({ state: "ready", value: updated });
          setStep("reading");
          if (updated.smartca) {
            setChecked(null);
            setExpired(false);
            setSmartca(updated.smartca);
            await handOver(updated.smartca);
          }
        }
      } catch (error) {
        if (needsSigningCode(error)) {
          code.ask(() => act(suffix, request));
          return;
        }
        throw error;
      }
    });
  }

  function viewPdf(report: TestReport) {
    const { uri, headers } = source(`${path}/pdf`);
    void run(() => openReportPdf(uri, headers, language, report.code || report.title));
  }

  const report = load.state === "ready" ? load.value : null;
  const failure = (
    <ActionProblem problem={problem?.load ?? null} gone={t("report.gone")} onRetry={() => problem?.retry()} />
  );
  return (
    <Screen
      title={report?.code || report?.title || t("report.title")}
      actions={
        report && <AskAssistant document={{ model: "medilab.test.report", id: report.id, name: report.code || report.title }} />
      }
      onRefresh={refresh}
      footer={
        report &&
        step === "reading" && (
          <ActionBar
            actions={
              smartca
                ? smartcaActions({ expired, busy, onOpen: () => void handOver(smartca), onCheck: check }, t)
                : actions(report, setStep, t)
            }
          >
            {failure}
          </ActionBar>
        )
      }
    >
      <LoadNotice load={load} gone={t("report.gone")} onRetry={reload} />
      {report && (
        <>
          <Details report={report} waiting={!!smartca} busy={busy} onViewPdf={() => viewPdf(report)} />
          {checked && checked.state !== "waiting" && <SmartcaOutcome outcome={checked} />}
          {smartca && (
            <SmartcaWaiting transaction={smartca} message={checked?.message ?? ""} missing={missing} />
          )}
          {step === "reading" && !smartca && !report.actions.sign && !report.actions.reject && (
            <>
              {failure}
              <View style={styles.readOnly}>
                <Icon name="lock-outline" size={18} />
                <Text style={[shared.detail, styles.readOnlyText]} testID="report-read-only">
                  {t("report.readOnly")}
                </Text>
              </View>
            </>
          )}
          <Signing
            visible={step === "signing" && !code.asking}
            report={report}
            busy={busy}
            failure={failure}
            onSign={() => act("/sign", { method: "POST", body: { confirmed: true, candidate_id: report.candidate_id } })}
            onCancel={() => setStep("reading")}
          />
          <Rejecting
            visible={step === "rejecting"}
            results={report.results}
            busy={busy}
            failure={failure}
            onReject={(reason, resultIds) =>
              act("/reject", { method: "POST", body: { reason, result_ids: resultIds } })
            }
            onCancel={() => setStep("reading")}
          />
          {code.sheet}
        </>
      )}
    </Screen>
  );
}

function actions(report: TestReport, onStep: (step: Step) => void, t: Translate): BarAction[] {
  const listed: BarAction[] = [];
  if (report.actions.sign) {
    listed.push({
      key: "sign",
      label: t("report.sign"),
      tone: "success",
      icon: "check-decagram-outline",
      testID: "report-sign",
      onPress: () => onStep("signing"),
    });
  }
  if (report.actions.reject) {
    listed.push({
      key: "reject",
      label: t("report.reject"),
      tone: "danger",
      icon: "close-circle-outline",
      testID: "report-reject",
      onPress: () => onStep("rejecting"),
    });
  }
  return listed;
}

function Details({
  report,
  waiting,
  busy,
  onViewPdf,
}: Readonly<{ report: TestReport; waiting: boolean; busy: boolean; onViewPdf: () => void }>) {
  const t = useT();
  const { language } = useSession();
  const facts: FactRow[] = [
    ["report.request", report.request_id === null ? report.request : null],
    ["report.customer", report.customer],
    ["report.version", `v${report.version}`],
    ["report.language", report.language_label],
    ["report.issuedAt", report.issued_at ? formatMoment(report.issued_at, language) : null],
    ["report.rejectionReason", report.rejection_reason || null],
  ];
  return (
    <>
      <RecordHead title={report.title} status={{ label: report.status_label, tone: reportTone(report.status) }}>
        {!!report.customer && <Fact icon="domain" text={report.customer} />}
      </RecordHead>
      {report.digital_signing_pending && !waiting && (
        <View style={styles.warning} accessibilityRole="alert">
          <Icon name="clock-outline" color={colors.warning} />
          <Text style={[shared.label, styles.warningText]}>{t("report.pendingSigning")}</Text>
        </View>
      )}
      <Sheet title={t("task.info")}>
        {report.request_id !== null && (
          <LinkRow
            icon="clipboard-list-outline"
            label={t("report.request")}
            detail={report.request}
            testID="report-open-request"
            onPress={() => router.push(testRequestPath(report.request_id!))}
          />
        )}
        <Facts facts={facts} />
        {report.can_view_pdf && (
          <Button
            label={t("report.viewPdf")}
            icon="file-pdf-box"
            tone="primary"
            disabled={busy}
            testID="report-view-pdf"
            onPress={onViewPdf}
          />
        )}
      </Sheet>
      {report.delivery && (
        <Sheet>
          <LinkRow
            icon="send-outline"
            label={t("report.delivery")}
            detail={[
              report.delivery.stage_label,
              report.delivery.stage ? report.delivery.method_label : "",
              report.delivery.delivered_at ? formatMoment(report.delivery.delivered_at, language) : "",
            ]
              .filter(Boolean)
              .join(" · ")}
            testID="report-open-delivery"
            onPress={() => router.push(reportDeliveryPath(report.id))}
          />
        </Sheet>
      )}
      {report.results.length > 0 && (
        <Sheet title={t("report.results")}>
          {report.results.map((result, index) => (
            <View key={result.id} style={index > 0 ? styles.divided : undefined}>
              <PrintedResultRow result={result} />
            </View>
          ))}
        </Sheet>
      )}
    </>
  );
}

function PrintedResultRow({ result }: Readonly<{ result: TestReportResult }>) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[result.code, result.parameter, result.value_display, result.conclusion_label]
        .filter(Boolean)
        .join(", ")}
      testID={`report-result-${result.id}`}
      style={({ pressed }) => [styles.resultRow, pressed && styles.pressed]}
      onPress={() => router.push(resultPath(result.id))}
    >
      <View style={styles.resultBody}>
        <View style={styles.resultHead}>
          <Text style={[shared.label, styles.resultTitle]} numberOfLines={2}>
            {`${result.code} – ${result.parameter}`}
          </Text>
          <Badge label={result.conclusion_label || result.status_label} tone={resultTone(result.status)} />
        </View>
        <Text style={styles.resultValue}>{result.value_display}</Text>
        {!!result.entered_by && <Fact icon="account-outline" text={result.entered_by} />}
      </View>
      <Icon name="chevron-right" size={20} color={colors.textMuted} />
    </Pressable>
  );
}

function Signing({
  visible,
  report,
  busy,
  failure,
  onSign,
  onCancel,
}: Readonly<{
  visible: boolean;
  report: TestReport;
  busy: boolean;
  failure: ReactNode;
  onSign: () => void;
  onCancel: () => void;
}>) {
  const t = useT();
  return (
    <BottomSheet visible={visible} title={t("report.confirmSignTitle")} onClose={onCancel}>
      <Text style={shared.text}>{t("report.confirmSign", { title: report.title })}</Text>
      {failure}
      <Button
        label={t("report.confirmSignButton")}
        icon="draw-pen"
        onPress={onSign}
        tone="success"
        disabled={busy}
        testID="report-confirm-sign"
      />
      <Button label={t("result.cancel")} onPress={onCancel} />
    </BottomSheet>
  );
}

function Rejecting({
  visible,
  results,
  busy,
  failure,
  onReject,
  onCancel,
}: Readonly<{
  visible: boolean;
  results: TestReportResult[];
  busy: boolean;
  failure: ReactNode;
  onReject: (reason: string, resultIds: number[]) => void;
  onCancel: () => void;
}>) {
  const t = useT();
  const [reason, setReason] = useState("");
  const [chosen, setChosen] = useState<number[]>([]);

  function toggle(resultId: number) {
    setChosen((current) =>
      current.includes(resultId) ? current.filter((item) => item !== resultId) : [...current, resultId],
    );
  }

  return (
    <BottomSheet visible={visible} title={t("report.confirmRejectTitle")} onClose={onCancel}>
      <View style={styles.field}>
        <Text style={shared.label}>{t("report.reason")}</Text>
        <TextInput
          accessibilityLabel={t("report.reason")}
          testID="report-reject-reason"
          style={[shared.input, shared.multiline]}
          value={reason}
          onChangeText={setReason}
          multiline
        />
      </View>
      <View style={styles.field}>
        <Text style={shared.label}>{t("report.chooseResults")}</Text>
        <ScrollView style={styles.choices} contentContainerStyle={styles.choicesContent} nestedScrollEnabled>
          {results.map((result) => {
            const checked = chosen.includes(result.id);
            return (
              <Pressable
                key={result.id}
                accessibilityRole="checkbox"
                accessibilityState={{ checked }}
                accessibilityLabel={`${result.code} – ${result.parameter}: ${result.value_display}`}
                testID={`report-reject-result-${result.id}`}
                style={[styles.choice, checked && styles.chosen]}
                onPress={() => toggle(result.id)}
              >
                <Icon
                  name={checked ? "checkbox-marked" : "checkbox-blank-outline"}
                  size={24}
                  color={checked ? colors.primary : colors.borderControl}
                />
                <View style={styles.choiceText}>
                  <Text style={shared.label}>{`${result.code} – ${result.parameter}`}</Text>
                  <Text style={shared.detail}>{result.value_display}</Text>
                </View>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>
      {failure}
      <Button
        label={t("report.confirmRejectButton")}
        icon="close-circle-outline"
        onPress={() => onReject(reason, chosen)}
        tone="danger"
        disabled={busy}
        testID="report-confirm-reject"
      />
      <Button label={t("result.cancel")} onPress={onCancel} />
    </BottomSheet>
  );
}

const styles = StyleSheet.create({
  readOnly: { flexDirection: "row", gap: space.sm, alignItems: "center" },
  readOnlyText: { flex: 1 },
  warning: {
    flexDirection: "row",
    alignItems: "center",
    gap: space.sm,
    padding: space.md,
    borderRadius: radius.surface,
    borderWidth: 1,
    borderColor: colors.warning,
    backgroundColor: colors.warningSoft,
  },
  warningText: { flex: 1 },
  divided: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border, paddingTop: space.sm },
  resultRow: { minHeight: layout.touch, flexDirection: "row", alignItems: "center", gap: space.sm, paddingVertical: 4 },
  pressed: { opacity: 0.6 },
  resultBody: { flex: 1, gap: 4 },
  resultHead: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  resultTitle: { flex: 1 },
  resultValue: { fontSize: 16, fontWeight: "600", color: colors.text },
  field: { gap: space.sm },
  choices: { maxHeight: 220 },
  choicesContent: { gap: space.sm },
  choice: {
    minHeight: layout.touch,
    flexDirection: "row",
    alignItems: "center",
    gap: space.md,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.surface,
    padding: space.md,
  },
  chosen: { borderColor: colors.primary, backgroundColor: colors.primaryLight },
  choiceText: { flex: 1, gap: 2 },
});
