import { router, useLocalSearchParams } from "expo-router";
import { memo, useCallback, useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { StyleSheet, Text, View } from "react-native";

import type { HandoverPreview, HandoverRecord, MySignature } from "../../api";
import { useReloadOnReturn } from "../../focus";
import { useLoad } from "../../load";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, radius, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { LoadNotice } from "../connection/LoadNotice";
import { handoverRecordPath, sampleAtSitePath } from "../documents/documentPath";
import { ActionBar, type BarAction } from "../shared/ActionBar";
import { BottomSheet } from "../shared/BottomSheet";
import { Button } from "../shared/Button";
import { Facts } from "../shared/Facts";
import { Icon } from "../shared/Icon";
import { LinkRow } from "../shared/LinkRow";
import { RecordHead } from "../shared/RecordHead";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";
import { UnsentCard } from "../shared/UnsentCard";
import { needsSigningCode, useSigningCode } from "../signature/SigningCode";
import { formatMoment } from "../tasks/taskText";
import { handoverStatus } from "./handoverText";
import { PdfPreview } from "./PdfPreview";
import { discardSignature, keepSignature, sendSignature, unsentSignature, type UnsentSignature } from "./signatureQueue";
import { SignaturePad } from "./SignaturePad";
import { signaturePng, type Stroke } from "./signaturePng";

type Step = "reading" | "signing" | "confirming";
type SignatureNeeded = "authenticator" | "signature";

/** What the staff member still has to set up on My Signature before the customer signs, or null when nothing. */
function missingSignature(mine: MySignature): SignatureNeeded | null {
  if (!mine.has_authenticator) {
    return "authenticator";
  }
  return mine.has_signature ? null : "signature";
}

/** A handover record the customer reads as the PDF that will be issued and signs by hand on the phone, once they reached
 * the PDF's end. The signature is kept on the phone with the token of the PDF shown, then sent from the confirmation
 * step; one MediLab did not get stays on the phone to send again or discard. A signed record is only shown. */
export function HandoverRecordScreen() {
  const t = useT();
  const { call } = useSession();
  const { id } = useLocalSearchParams<{ id: string }>();
  const recordId = Number(id);
  const { load, setLoad, reload } = useRecord<HandoverRecord>(`/handover-records/${encodeURIComponent(id)}`);
  const { load: kept, reload: reloadKept } = useLoad(useCallback(() => unsentSignature(recordId), [recordId]));
  const { problem, busy, run } = useAction();
  const code = useSigningCode();
  const [step, setStep] = useState<Step>("reading");
  const [signatureNeeded, setSignatureNeeded] = useState<SignatureNeeded | null>(null);
  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const [pad, setPad] = useState({ width: 0, height: 0 });
  const signed = load.state === "ready" && load.value.status === "signed";
  const canSign = load.state === "ready" && load.value.can_sign;
  const readPreview = useCallback(
    async () => (canSign ? call<HandoverPreview>(`/handover-records/${encodeURIComponent(id)}/preview`) : null),
    [call, id, canSign],
  );
  const { load: preview, reload: reloadPreview } = useLoad(readPreview);
  const [readToEnd, setReadToEnd] = useState(false);
  const shown = preview.state === "ready" ? preview.value : null;
  useReloadOnReturn(
    useCallback(() => {
      setSignatureNeeded(null);
      void reloadKept();
    }, [reloadKept]),
  );

  // A signature kept for a record that is signed now, on this phone or another, has nothing left to do.
  useEffect(() => {
    if (signed && kept.state === "ready" && kept.value) {
      discardSignature(recordId);
      void reloadKept();
    }
  }, [signed, kept, reloadKept, recordId]);

  function settle(action: () => Promise<HandoverRecord | null | void>) {
    return run(async () => {
      try {
        const record = await action();
        if (record) {
          setLoad({ state: "ready", value: record });
        }
      } finally {
        await reloadKept();
      }
    });
  }

  // The staff member's signature goes with the customer's, so the phone needs a kept signature, an authenticator and a
  // signing code before the customer signs.
  function startSigning() {
    void run(async () => {
      const mine = await call<MySignature>("/me/signature");
      if (!mine) {
        return;
      }
      const missing = missingSignature(mine);
      setSignatureNeeded(missing);
      if (missing) {
        return;
      }
      if (mine.confirmed_until) {
        setStep("signing");
      } else {
        code.ask(() => setStep("signing"));
      }
    });
  }

  function send(signature: UnsentSignature) {
    return settle(async () => {
      try {
        return await sendSignature(signature, call);
      } catch (error) {
        // The window closed while the customer signed: the signature stays on the phone and is sent after the code.
        if (needsSigningCode(error)) {
          code.ask(() => void send(signature));
          return null;
        }
        throw error;
      }
    });
  }

  // The correction is a draft of its own, which the customer reads and signs as the first.
  function correct() {
    void run(async () => {
      const draft = await call<HandoverRecord>(`/handover-records/${encodeURIComponent(id)}/correct`, { method: "POST" });
      if (draft) {
        router.push(handoverRecordPath(draft.id));
      }
    });
  }

  async function confirm() {
    if (!shown) {
      return;
    }
    const signature = await keepSignature(recordId, signaturePng(strokes, pad.width, pad.height), shown.token);
    setStrokes([]);
    setStep("reading");
    await send(signature);
  }

  const record = load.state === "ready" ? load.value : null;
  const waiting = kept.state === "ready" && !signed ? kept.value : null;
  const offersSigning = step === "reading" && !!record?.can_sign && !waiting;
  const actions: BarAction[] = [];
  if (offersSigning) {
    actions.push({
      key: "sign",
      label: t("handover.sign"),
      tone: "primary",
      icon: "draw-pen",
      testID: "handover-sign",
      disabled: !readToEnd || !shown,
      onPress: startSigning,
    });
  }
  if (step === "reading" && record?.can_correct) {
    actions.push({
      key: "correct",
      label: t("handover.correct"),
      tone: "primary",
      icon: "pencil-outline",
      testID: "handover-correct",
      disabled: busy,
      onPress: correct,
    });
  }
  return (
    <Screen
      title={record?.code ?? t("handover.title")}
      scrollEnabled={step !== "signing"}
      footer={
        record && (
          <ActionBar actions={actions}>
            <ActionProblem problem={problem?.load ?? null} gone={t("handover.gone")} onRetry={() => problem?.retry()} />
          </ActionBar>
        )
      }
    >
      <LoadNotice load={load} gone={t("handover.gone")} onRetry={reload} />
      {record && (
        <>
          {/* The signature box replaces the record, so that it and its buttons fit the screen that stops scrolling. */}
          {offersSigning && (
            <Sheet title={t("handover.preview")}>
              <LoadNotice load={preview} gone={t("handover.gone")} onRetry={reloadPreview} />
              {shown && <PdfPreview pdf={shown.pdf} label={t("handover.preview")} onEnd={() => setReadToEnd(true)} />}
              <Text style={shared.detail} testID="handover-read-hint">
                {t(readToEnd ? "handover.readDone" : "handover.readToEnd")}
              </Text>
            </Sheet>
          )}
          {step !== "signing" && <Details record={record} />}
          {step === "reading" && signed && <ReadOnlyNote />}
          {signatureNeeded && step === "reading" && <SignatureNeededSheet needed={signatureNeeded} />}
          {waiting && (
            <UnsentCard
              label={t("handover.unsent")}
              send={t("handover.send")}
              discard={t("handover.discard")}
              busy={busy}
              onSend={() => send(waiting)}
              onDiscard={() => settle(async () => discardSignature(recordId))}
              testID="unsent-signature"
            />
          )}
          {step === "signing" && (
            <SigningSheet
              strokes={strokes}
              onDraw={setStrokes}
              onLayout={setPad}
              onNext={() => setStep("confirming")}
              onCancel={() => setStep("reading")}
            />
          )}
          <BottomSheet visible={step === "confirming"} title={t("handover.confirmSign")} onClose={() => setStep("signing")}>
            <SignaturePad label={t("handover.pad")} strokes={strokes} />
            <Text style={shared.text}>{t("handover.confirm", { name: record.handed_over_by, code: record.code })}</Text>
            <Button label={t("handover.confirmSign")} icon="check" onPress={confirm} tone="success" disabled={busy} testID="handover-confirm" />
            <Button label={t("handover.clear")} icon="eraser" onPress={() => setStep("signing")} />
          </BottomSheet>
          {code.sheet}
        </>
      )}
    </Screen>
  );
}

function ReadOnlyNote() {
  const t = useT();
  return (
    <View style={styles.readOnly}>
      <Icon name="lock-outline" size={18} />
      <Text style={[shared.detail, styles.readOnlyText]} testID="handover-read-only">
        {t("handover.readOnly")}
      </Text>
    </View>
  );
}

/** Tells the staff member what My Signature still needs before the customer signs, and opens it. */
function SignatureNeededSheet({ needed }: Readonly<{ needed: SignatureNeeded }>) {
  const t = useT();
  return (
    <Sheet title={t("menu.mySignature")}>
      <Text accessibilityRole="alert" style={shared.error}>
        {t(needed === "authenticator" ? "handover.noAuthenticator" : "handover.noSignature")}
      </Text>
      <Button
        label={t("handover.openMySignature")}
        icon="draw-pen"
        tone="primary"
        onPress={() => router.push("/my-signature")}
        testID="handover-open-my-signature"
      />
    </Sheet>
  );
}

/** The box the customer signs in, replacing the record on the screen. */
function SigningSheet({
  strokes,
  onDraw,
  onLayout,
  onNext,
  onCancel,
}: Readonly<{
  strokes: Stroke[];
  onDraw: Dispatch<SetStateAction<Stroke[]>>;
  onLayout: (size: { width: number; height: number }) => void;
  onNext: () => void;
  onCancel: () => void;
}>) {
  const t = useT();
  return (
    <Sheet title={t("handover.pad")}>
      <Text style={shared.text}>{t("handover.padHint")}</Text>
      <SignaturePad label={t("handover.pad")} strokes={strokes} onDraw={onDraw} onLayout={onLayout} />
      <Button label={t("handover.next")} icon="arrow-right" onPress={onNext} tone="primary" disabled={!strokes.length} testID="handover-next" />
      <View style={styles.row}>
        <View style={styles.slot}>
          <Button label={t("handover.clear")} icon="eraser" onPress={() => onDraw([])} disabled={!strokes.length} />
        </View>
        <View style={styles.slot}>
          <Button label={t("handover.cancel")} onPress={onCancel} />
        </View>
      </View>
    </Sheet>
  );
}

const Details = memo(function Details({ record }: Readonly<{ record: HandoverRecord }>) {
  const t = useT();
  const { language } = useSession();
  const status = handoverStatus(record.status);
  return (
    <>
      <RecordHead title={record.code} status={{ label: t(status.label), tone: status.tone }} />
      <Sheet title={t("task.info")}>
        <Facts
          facts={[
            ["handover.request", record.request],
            ["handover.handedOverBy", record.handed_over_by],
            ["handover.handedOverAt", formatMoment(record.handed_over_at, language)],
            ["handover.receivedBy", record.received_by],
            ["handover.corrects", record.corrected_record?.code ?? ""],
            ["handover.signedAt", record.signed_at ? formatMoment(record.signed_at, language) : ""],
            ["handover.signedDevice", record.signed_device],
          ]}
        />
      </Sheet>
      <Sheet title={t("handover.samples")}>
        {record.samples.map((sample, index) => (
          <View key={sample.code} style={[styles.sample, index > 0 && styles.divided]}>
            {record.can_record && !!record.corrected_record && (
              <LinkRow
                icon="test-tube"
                label={t("task.recordAtSite", { code: sample.code })}
                testID={`handover-sample-${sample.sample_id}`}
                onPress={() => router.push(sampleAtSitePath(record.id, { id: sample.sample_id, code: sample.code }))}
              />
            )}
            <Text style={shared.label}>{[sample.code, sample.customer_sample_name].filter(Boolean).join(" – ")}</Text>
            <Text style={shared.text}>{[sample.sample_type, sample.physical_state, sample.packaging_type, sample.condition].filter(Boolean).join(" · ")}</Text>
            <Text style={shared.detail}>
              {t("handover.counts", { actual: sample.actual_count, expected: sample.expected_count || sample.actual_count })}
            </Text>
            {!!sample.condition_note && <Text style={shared.detail}>{sample.condition_note}</Text>}
          </View>
        ))}
      </Sheet>
    </>
  );
});

const styles = StyleSheet.create({
  readOnly: { flexDirection: "row", gap: space.sm, alignItems: "center" },
  readOnlyText: { flex: 1 },
  row: { flexDirection: "row", gap: space.sm },
  slot: { flex: 1 },
  sample: { gap: 2, paddingVertical: space.xs },
  divided: {
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
    paddingTop: space.md,
    borderRadius: radius.control,
  },
});
