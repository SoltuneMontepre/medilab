import { useState } from "react";
import { StyleSheet, Text, TextInput, View } from "react-native";

import { ApiError, UnreachableError } from "../../api";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { BottomSheet } from "../shared/BottomSheet";
import { Button } from "../shared/Button";

const CONFIRMATION_REQUIRED = "confirmation_required";
const CODE = /^\d{6}$/;

/** Whether MediLab refused a signature until the person enters a code of their signing authenticator on this phone. */
export function needsSigningCode(error: unknown): boolean {
  return error instanceof ApiError && error.code === CONFIRMATION_REQUIRED;
}

/** Asks for a signing code, then goes on with what needed it. The sheet goes in the screen; ask() opens it. */
export function useSigningCode() {
  const [next, setNext] = useState<(() => void) | null>(null);
  return {
    asking: next !== null,
    ask: (then: () => void) => setNext(() => then),
    sheet: (
      <SigningCodeSheet
        visible={next !== null}
        onConfirmed={() => {
          setNext(null);
          next?.();
        }}
        onCancel={() => setNext(null)}
      />
    ),
  };
}

/** The code the person's authenticator app shows, which lets this phone sign for the minutes MediLab sets. */
function SigningCodeSheet({
  visible,
  onConfirmed,
  onCancel,
}: Readonly<{ visible: boolean; onConfirmed: () => void; onCancel: () => void }>) {
  const t = useT();
  const { call } = useSession();
  const [code, setCode] = useState("");
  const [refusal, setRefusal] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function confirm() {
    setBusy(true);
    setRefusal(null);
    try {
      await call("/signing-confirmation", { method: "POST", body: { code } });
      setCode("");
      onConfirmed();
    } catch (error) {
      if (error instanceof ApiError) {
        setRefusal(error.message);
      } else if (error instanceof UnreachableError) {
        setRefusal(t("signingCode.unreachable"));
      } else {
        throw error;
      }
      setCode("");
    } finally {
      setBusy(false);
    }
  }

  function close() {
    setCode("");
    setRefusal(null);
    onCancel();
  }

  return (
    <BottomSheet visible={visible} title={t("signingCode.title")} onClose={close} testID="signing-code-sheet">
      <Text style={shared.text}>{t("signingCode.hint")}</Text>
      <View style={styles.field}>
        <Text style={shared.label}>{t("signingCode.code")}</Text>
        <TextInput
          accessibilityLabel={t("signingCode.code")}
          style={[shared.input, styles.code]}
          value={code}
          onChangeText={(text) => setCode(text.replace(/\D/g, "").slice(0, 6))}
          keyboardType="number-pad"
          inputMode="numeric"
          autoComplete="one-time-code"
          textContentType="oneTimeCode"
          maxLength={6}
          autoFocus
          testID="signing-code"
        />
      </View>
      {refusal && (
        <Text accessibilityRole="alert" style={shared.error} testID="signing-code-refusal">
          {refusal}
        </Text>
      )}
      <Button
        label={t("signingCode.confirm")}
        icon="shield-check-outline"
        onPress={confirm}
        tone="primary"
        disabled={busy || !CODE.test(code)}
        testID="signing-code-confirm"
      />
      <Button label={t("signingCode.cancel")} onPress={close} />
    </BottomSheet>
  );
}

const styles = StyleSheet.create({
  field: { gap: 6 },
  code: { fontSize: 24, letterSpacing: 8, textAlign: "center" },
});
