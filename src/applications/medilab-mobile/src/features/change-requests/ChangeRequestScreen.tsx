import { router, useLocalSearchParams } from "expo-router";
import { useState, type ReactNode } from "react";
import { StyleSheet, Text, TextInput, View } from "react-native";

import type { Call, ChangeRequest } from "../../api";
import type { Translate } from "../../i18n";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { LoadNotice } from "../connection/LoadNotice";
import { documentPath } from "../documents/documentPath";
import { changeRequestTone } from "../reports/reportText";
import { ActionBar, type BarAction } from "../shared/ActionBar";
import { BottomSheet } from "../shared/BottomSheet";
import { Button } from "../shared/Button";
import { Facts } from "../shared/Facts";
import { Icon } from "../shared/Icon";
import { LinkRow } from "../shared/LinkRow";
import { RecordHead } from "../shared/RecordHead";
import { AskAssistant } from "../assistant/AskAssistant";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";
import { needsSigningCode, useSigningCode } from "../signature/SigningCode";
import { Fact } from "../tasks/TaskRow";
import { formatMoment } from "../tasks/taskText";

type Step = "reading" | "approving" | "rejecting";

/** A change request on Medilab Mobile: reading what is to change and why, opening its target document, approving it
 * with confirmation, or rejecting it with a reason. */
export function ChangeRequestScreen() {
  const t = useT();
  const { call } = useSession();
  const { id } = useLocalSearchParams<{ id: string }>();
  const path = `/change-requests/${encodeURIComponent(id)}`;
  const { load, setLoad, reload, refresh } = useRecord<ChangeRequest>(path);
  const { problem, busy, run } = useAction();
  const code = useSigningCode();
  const [step, setStep] = useState<Step>("reading");

  function act(suffix: string, request: Omit<Call, "key">) {
    void run(async () => {
      try {
        const updated = await call<ChangeRequest>(path + suffix, request);
        if (updated) {
          setLoad({ state: "ready", value: updated });
          setStep("reading");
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

  const change = load.state === "ready" ? load.value : null;
  const failure = (
    <ActionProblem problem={problem?.load ?? null} gone={t("changeRequest.gone")} onRetry={() => problem?.retry()} />
  );
  return (
    <Screen
      title={change?.code ?? t("changeRequest.title")}
      actions={change && <AskAssistant document={{ model: "medilab.change.request", id: change.id, name: change.code }} />}
      onRefresh={refresh}
      footer={change && step === "reading" && <ActionBar actions={actions(change, setStep, t)}>{failure}</ActionBar>}
    >
      <LoadNotice load={load} gone={t("changeRequest.gone")} onRetry={reload} />
      {change && (
        <>
          <Details change={change} />
          {step === "reading" && !change.actions.sign && !change.actions.reject && (
            <View style={styles.readOnly}>
              <Icon name="lock-outline" size={18} />
              <Text style={[shared.detail, styles.readOnlyText]} testID="change-request-read-only">
                {t("changeRequest.readOnly")}
              </Text>
            </View>
          )}
          <Approving
            visible={step === "approving" && !code.asking}
            change={change}
            busy={busy}
            failure={failure}
            onApprove={() => act("/sign", { method: "POST", body: { confirmed: true } })}
            onCancel={() => setStep("reading")}
          />
          <Rejecting
            visible={step === "rejecting"}
            busy={busy}
            failure={failure}
            onReject={(reason) => act("/reject", { method: "POST", body: { reason } })}
            onCancel={() => setStep("reading")}
          />
          {code.sheet}
        </>
      )}
    </Screen>
  );
}

function actions(change: ChangeRequest, onStep: (step: Step) => void, t: Translate): BarAction[] {
  const listed: BarAction[] = [];
  if (change.actions.sign) {
    listed.push({
      key: "approve",
      label: t("changeRequest.approve"),
      tone: "success",
      icon: "check-decagram-outline",
      testID: "change-request-approve",
      onPress: () => onStep("approving"),
    });
  }
  if (change.actions.reject) {
    listed.push({
      key: "reject",
      label: t("changeRequest.reject"),
      tone: "danger",
      icon: "close-circle-outline",
      testID: "change-request-reject",
      onPress: () => onStep("rejecting"),
    });
  }
  return listed;
}

function Details({ change }: Readonly<{ change: ChangeRequest }>) {
  const t = useT();
  const { language } = useSession();
  return (
    <>
      <RecordHead title={change.code} status={{ label: change.status_label, tone: changeRequestTone(change.status) }}>
        {!!change.requested_by && <Fact icon="account-outline" text={change.requested_by} />}
      </RecordHead>
      <Sheet title={t("changeRequest.change")}>
        <Text style={shared.text}>{change.requested_change}</Text>
        <Facts
          facts={[
            ["changeRequest.reason", change.reason],
            ["changeRequest.requestedBy", change.requested_by],
            ["changeRequest.requestedAt", change.requested_at ? formatMoment(change.requested_at, language) : null],
            ["changeRequest.rejectionReason", change.rejection_reason || null],
          ]}
        />
      </Sheet>
      {Boolean(change.document_name || change.document || change.new_document) && (
        <Sheet title={t("changeRequest.document")}>
          {change.document ? (
            <LinkRow
              icon="file-document-outline"
              label={t("changeRequest.openDocument", { name: change.document_name || change.document.code })}
              testID="change-request-open-document"
              onPress={() => router.push(documentPath(change.document!))}
            />
          ) : (
            <Text style={shared.label}>{change.document_name}</Text>
          )}
          {change.new_document && (
            <LinkRow
              icon="file-check-outline"
              label={t("changeRequest.openNewVersion", {
                name: change.new_document.code || String(change.new_document.id),
              })}
              testID="change-request-open-new"
              onPress={() => router.push(documentPath(change.new_document!))}
            />
          )}
        </Sheet>
      )}
    </>
  );
}

function Approving({
  visible,
  change,
  busy,
  failure,
  onApprove,
  onCancel,
}: Readonly<{
  visible: boolean;
  change: ChangeRequest;
  busy: boolean;
  failure: ReactNode;
  onApprove: () => void;
  onCancel: () => void;
}>) {
  const t = useT();
  return (
    <BottomSheet visible={visible} title={t("changeRequest.confirmApproveTitle")} onClose={onCancel}>
      <Text style={shared.text}>
        {t("changeRequest.confirmApprove", { code: change.code, document: change.document_name || change.code })}
      </Text>
      {failure}
      <Button
        label={t("changeRequest.confirmApproveButton")}
        icon="draw-pen"
        onPress={onApprove}
        tone="success"
        disabled={busy}
        testID="change-request-confirm-approve"
      />
      <Button label={t("result.cancel")} onPress={onCancel} />
    </BottomSheet>
  );
}

function Rejecting({
  visible,
  busy,
  failure,
  onReject,
  onCancel,
}: Readonly<{
  visible: boolean;
  busy: boolean;
  failure: ReactNode;
  onReject: (reason: string) => void;
  onCancel: () => void;
}>) {
  const t = useT();
  const [reason, setReason] = useState("");
  return (
    <BottomSheet visible={visible} title={t("changeRequest.confirmRejectTitle")} onClose={onCancel}>
      <View style={styles.field}>
        <Text style={shared.label}>{t("changeRequest.rejectReason")}</Text>
        <TextInput
          accessibilityLabel={t("changeRequest.rejectReason")}
          testID="change-request-reject-reason"
          style={[shared.input, shared.multiline]}
          value={reason}
          onChangeText={setReason}
          multiline
        />
      </View>
      {failure}
      <Button
        label={t("changeRequest.confirmRejectButton")}
        icon="close-circle-outline"
        onPress={() => onReject(reason)}
        tone="danger"
        disabled={busy}
        testID="change-request-confirm-reject"
      />
      <Button label={t("result.cancel")} onPress={onCancel} />
    </BottomSheet>
  );
}

const styles = StyleSheet.create({
  readOnly: { flexDirection: "row", gap: space.sm, alignItems: "center" },
  readOnlyText: { flex: 1 },
  field: { gap: space.xs },
});
