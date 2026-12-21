import { useLocalSearchParams } from "expo-router";
import { useState, type ReactNode } from "react";
import { Linking, Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import {
  ApiError,
  type ReportDelivery,
  type ReportDeliveryRecord,
  type ReportDeliveryStart,
  type ReportDeliveryStartForm,
  type ReportDeliveryStartMethod,
  type ReportRecipient,
} from "../../api";
import type { MessageKey } from "../../i18n";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, layout, radius, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { LoadNotice } from "../connection/LoadNotice";
import { ActionBar, type BarAction } from "../shared/ActionBar";
import { BottomSheet } from "../shared/BottomSheet";
import { Button } from "../shared/Button";
import { Facts } from "../shared/Facts";
import { Icon } from "../shared/Icon";
import { LinkRow } from "../shared/LinkRow";
import { Notice } from "../shared/Notice";
import { Pills } from "../shared/Pills";
import { RecordHead } from "../shared/RecordHead";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";
import { parseDeadline, typedMoment } from "../tasks/deadline";
import { Fact } from "../tasks/TaskRow";
import { formatMoment } from "../tasks/taskText";
import { deliveryTone } from "./reportText";

type Step = "reading" | "starting" | "recording" | "revoking";

const METHODS: { value: ReportDeliveryStartMethod; label: MessageKey }[] = [
  { value: "email", label: "delivery.byEmail" },
  { value: "in_person", label: "delivery.inPerson" },
  { value: "post", label: "delivery.byPost" },
];

const STARTS: Record<ReportDeliveryStartMethod, MessageKey> = {
  email: "delivery.startsEmail",
  in_person: "delivery.startsInPerson",
  post: "delivery.startsPost",
};

/** The delivery of an issued test report to the customer, as the web's report form shows it: started by email, in
 * person or by post to the customer or one of its contacts, recorded with who received it and when, and revoked by
 * the person who recorded it by mistake. */
export function ReportDeliveryScreen() {
  const t = useT();
  const { call } = useSession();
  const { id } = useLocalSearchParams<{ id: string }>();
  const path = `/test-reports/${encodeURIComponent(id)}/delivery`;
  const { load, setLoad, reload, refresh } = useRecord<ReportDelivery>(path);
  const { problem, busy, run } = useAction();
  const [step, setStep] = useState<Step>("reading");
  const [form, setForm] = useState<ReportDeliveryStartForm | null>(null);

  function openStart() {
    void run(async () => {
      const opened = await call<ReportDeliveryStartForm>(`${path}/start`);
      if (opened) {
        setForm(opened);
        setStep("starting");
      }
    });
  }

  // A start refused, such as one MediLab took before its answer was lost, reads the delivery again.
  function send(suffix: string, body?: object) {
    void run(async () => {
      try {
        const updated = await call<ReportDelivery>(path + suffix, { method: "POST", body });
        if (updated) {
          setLoad({ state: "ready", value: updated });
          setStep("reading");
        }
      } catch (error) {
        if (suffix === "/start" && error instanceof ApiError && error.code !== "not_found") {
          void refresh();
        }
        throw error;
      }
    });
  }

  const delivery = load.state === "ready" ? load.value : null;
  // Only a problem of the last action shows above the buttons, so a delivery without actions has no bar.
  const failure = problem && <ActionProblem problem={problem.load} gone={t("delivery.gone")} onRetry={() => problem?.retry()} />;
  const actions: BarAction[] = [];
  if (delivery?.actions.start_delivery) {
    actions.push({
      key: "start",
      label: t("delivery.start"),
      tone: "primary",
      icon: "send-outline",
      testID: "delivery-start",
      disabled: busy,
      onPress: openStart,
    });
  }
  if (delivery?.actions.record_delivery) {
    actions.push({
      key: "record",
      label: t("delivery.record"),
      tone: "success",
      icon: "check-circle-outline",
      testID: "delivery-record",
      onPress: () => setStep("recording"),
    });
  }
  if (delivery?.actions.revoke_delivery) {
    actions.push({
      key: "revoke",
      label: t("delivery.revoke"),
      tone: "danger",
      icon: "undo-variant",
      testID: "delivery-revoke",
      onPress: () => setStep("revoking"),
    });
  }
  return (
    <Screen
      title={delivery?.code || t("delivery.title")}
      onRefresh={refresh}
      footer={delivery && step === "reading" && <ActionBar actions={actions}>{failure}</ActionBar>}
    >
      <LoadNotice load={load} gone={t("delivery.gone")} onRetry={reload} />
      {delivery && (
        <>
          <Details delivery={delivery} />
          {form && step === "starting" && (
            <Starting
              visible
              form={form}
              busy={busy}
              failure={failure}
              onStart={(body) => send("/start", body)}
              onCancel={() => setStep("reading")}
            />
          )}
          {step === "recording" && (
            <Recording
              visible
              delivery={delivery}
              busy={busy}
              failure={failure}
              onRecord={(body) => send("/record", body)}
              onCancel={() => setStep("reading")}
            />
          )}
          <BottomSheet visible={step === "revoking"} title={t("delivery.revoke")} onClose={() => setStep("reading")}>
            <Text style={shared.text}>{t("delivery.revokeConfirm", { code: delivery.code })}</Text>
            {failure}
            <Button
              label={t("delivery.confirmRevoke")}
              icon="undo-variant"
              tone="danger"
              disabled={busy}
              testID="delivery-confirm-revoke"
              onPress={() => send("/revoke")}
            />
            <Button label={t("result.cancel")} onPress={() => setStep("reading")} />
          </BottomSheet>
        </>
      )}
    </Screen>
  );
}

function Details({ delivery }: Readonly<{ delivery: ReportDelivery }>) {
  const t = useT();
  const { language } = useSession();
  const moment = (value: string | null) => (value ? formatMoment(value, language) : null);
  const waiting = delivery.stage !== null && delivery.stage !== "sent" && delivery.waiting_days > 0;
  const recipient = delivery.recipient;
  return (
    <>
      <RecordHead
        title={delivery.code}
        status={delivery.stage_label ? { label: delivery.stage_label, tone: deliveryTone(delivery.stage) } : undefined}
      >
        {!!delivery.customer && <Fact icon="domain" text={delivery.customer} />}
        {waiting && (
          <Fact
            icon="clock-outline"
            alert={delivery.late}
            text={t(delivery.late ? "delivery.late" : "delivery.waiting", { days: delivery.waiting_days })}
          />
        )}
      </RecordHead>
      {!!delivery.start_refusal && <Notice text={delivery.start_refusal} testID="delivery-start-refusal" />}
      <Sheet title={t("task.info")}>
        <Facts
          facts={[
            ["report.request", delivery.request],
            ["delivery.method", delivery.stage ? delivery.method_label : null],
            ["delivery.note", delivery.note],
            ["delivery.pickupAt", moment(delivery.pickup_at)],
            ["delivery.startedAt", moment(delivery.started_at)],
            ["delivery.startedBy", delivery.started_by],
            ["delivery.postingBy", delivery.posting_by],
            ["delivery.deliveredAt", moment(delivery.delivered_at)],
            ["delivery.deliveredBy", delivery.delivered_by],
            ["delivery.receivedBy", delivery.received_by],
          ]}
        />
      </Sheet>
      {recipient && (
        <Sheet title={t("delivery.recipient")}>
          <Facts
            facts={[
              ["delivery.recipient", recipient.name],
              ["delivery.email", recipient.email],
              ["delivery.address", recipient.address],
            ]}
          />
          {!!recipient.phone && (
            <LinkRow
              icon="phone-outline"
              label={t("delivery.call", { phone: recipient.phone })}
              testID="delivery-call"
              onPress={() => Linking.openURL(`tel:${recipient.phone}`)}
            />
          )}
        </Sheet>
      )}
    </>
  );
}

/** The web's Start Delivery form: the method, the recipient among the customer's contacts, the postal address by post
 * and the pickup appointment in person, with what starting does by that method. */
function Starting({
  visible,
  form,
  busy,
  failure,
  onStart,
  onCancel,
}: Readonly<{
  visible: boolean;
  form: ReportDeliveryStartForm;
  busy: boolean;
  failure: ReactNode;
  onStart: (body: ReportDeliveryStart) => void;
  onCancel: () => void;
}>) {
  const t = useT();
  const [method, setMethod] = useState(form.method);
  const [recipientId, setRecipientId] = useState(form.recipient_id);
  const [address, setAddress] = useState(form.postal_address);
  const [pickup, setPickup] = useState("");
  const recipient = form.recipients.find((contact) => contact.id === recipientId) ?? null;
  const pickupAt = pickup.trim() ? parseDeadline(pickup) : null;
  const badPickup = method === "in_person" && !!pickup.trim() && !pickupAt;
  const ready = !!recipient && (method !== "email" || recipient.emailable) && (method !== "post" || !!address.trim()) && !badPickup;

  // As the web's form, choosing a recipient for a post with no address yet proposes the recipient's address.
  function choose(contact: ReportRecipient) {
    setRecipientId(contact.id);
    if (method === "post" && !address.trim()) {
      setAddress(contact.address);
    }
  }

  function start() {
    if (!recipient) {
      return;
    }
    const body: ReportDeliveryStart = { method, recipient_id: recipient.id };
    if (method === "post") {
      body.postal_address = address.trim();
    }
    if (method === "in_person") {
      body.pickup_at = pickupAt ? pickupAt.toISOString() : null;
    }
    onStart(body);
  }

  return (
    <BottomSheet visible={visible} title={t("delivery.start")} onClose={onCancel}>
      <View style={styles.field}>
        <Text style={shared.label}>{t("delivery.method")}</Text>
        <Pills
          options={METHODS.map(({ value, label }) => ({ value, label: t(label) }))}
          chosen={method}
          onChoose={setMethod}
          testID="delivery-method"
        />
        <Text style={shared.detail}>{t(STARTS[method])}</Text>
      </View>
      <View style={styles.field}>
        <Text style={shared.label}>{t("delivery.recipient")}</Text>
        {form.recipients.map((contact) => (
          <RecipientChoice
            key={contact.id}
            contact={contact}
            chosen={contact.id === recipientId}
            emailOnly={method === "email"}
            onChoose={() => choose(contact)}
          />
        ))}
      </View>
      {method === "post" && (
        <View style={styles.field}>
          <Text style={shared.label}>{t("delivery.postalAddress")}</Text>
          <TextInput
            accessibilityLabel={t("delivery.postalAddress")}
            testID="delivery-postal-address"
            style={[shared.input, shared.multiline]}
            value={address}
            onChangeText={setAddress}
            multiline
          />
        </View>
      )}
      {method === "in_person" && (
        <View style={styles.field}>
          <Text style={shared.label}>{t("delivery.pickupAt")}</Text>
          <TextInput
            accessibilityLabel={t("delivery.pickupAt")}
            testID="delivery-pickup-at"
            style={shared.input}
            value={pickup}
            onChangeText={setPickup}
            autoCapitalize="none"
          />
          <Text style={badPickup ? shared.error : shared.detail}>{t("delivery.momentHint")}</Text>
        </View>
      )}
      {failure}
      <Button
        label={t("delivery.confirmStart")}
        icon="send-outline"
        tone="primary"
        disabled={busy || !ready}
        testID="delivery-confirm-start"
        onPress={start}
      />
      <Button label={t("result.cancel")} onPress={onCancel} />
    </BottomSheet>
  );
}

/** A contact the report may go to; by email, one without a usable address cannot be chosen. */
function RecipientChoice({
  contact,
  chosen,
  emailOnly,
  onChoose,
}: Readonly<{ contact: ReportRecipient; chosen: boolean; emailOnly: boolean; onChoose: () => void }>) {
  const t = useT();
  const disabled = emailOnly && !contact.emailable;
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ checked: chosen, disabled }}
      accessibilityLabel={contact.name}
      disabled={disabled}
      testID={`delivery-recipient-${contact.id}`}
      style={[styles.choice, chosen && styles.chosen, disabled && shared.disabled]}
      onPress={onChoose}
    >
      <Icon name={chosen ? "radiobox-marked" : "radiobox-blank"} size={24} color={chosen ? colors.primary : colors.borderControl} />
      <View style={styles.choiceText}>
        <Text style={shared.label}>{contact.name}</Text>
        {!!contact.email && <Text style={shared.detail}>{contact.email}</Text>}
        {disabled && <Text style={shared.detail}>{t("delivery.notEmailable")}</Text>}
      </View>
    </Pressable>
  );
}

/** The web's Record Delivery form: who received the report, the recipient by default, and when, now by default. */
function Recording({
  visible,
  delivery,
  busy,
  failure,
  onRecord,
  onCancel,
}: Readonly<{
  visible: boolean;
  delivery: ReportDelivery;
  busy: boolean;
  failure: ReactNode;
  onRecord: (body: ReportDeliveryRecord) => void;
  onCancel: () => void;
}>) {
  const t = useT();
  const [receiver, setReceiver] = useState(delivery.recipient?.name ?? "");
  const [when, setWhen] = useState(() => typedMoment(new Date()));
  const deliveredAt = parseDeadline(when);

  function record() {
    if (!deliveredAt) {
      return;
    }
    const body: ReportDeliveryRecord = { delivered_at: deliveredAt.toISOString() };
    if (receiver.trim()) {
      body.received_by = receiver.trim();
    }
    onRecord(body);
  }

  return (
    <BottomSheet visible={visible} title={t("delivery.record")} onClose={onCancel}>
      <View style={styles.field}>
        <Text style={shared.label}>{t("delivery.receivedBy")}</Text>
        <TextInput
          accessibilityLabel={t("delivery.receivedBy")}
          testID="delivery-received-by"
          style={shared.input}
          value={receiver}
          onChangeText={setReceiver}
        />
      </View>
      <View style={styles.field}>
        <Text style={shared.label}>{t("delivery.deliveredAt")}</Text>
        <TextInput
          accessibilityLabel={t("delivery.deliveredAt")}
          testID="delivery-delivered-at"
          style={shared.input}
          value={when}
          onChangeText={setWhen}
          autoCapitalize="none"
        />
        <Text style={deliveredAt ? shared.detail : shared.error}>{t("delivery.momentHint")}</Text>
      </View>
      {failure}
      <Button
        label={t("delivery.confirmRecord")}
        icon="check-circle-outline"
        tone="success"
        disabled={busy || !deliveredAt}
        testID="delivery-confirm-record"
        onPress={record}
      />
      <Button label={t("result.cancel")} onPress={onCancel} />
    </BottomSheet>
  );
}

const styles = StyleSheet.create({
  field: { gap: 6 },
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
