import { launchImageLibraryAsync } from "expo-image-picker";
import { useState } from "react";
import { Image, StyleSheet, Text, View } from "react-native";

import type { MySignature } from "../../api";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, radius, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { LoadNotice } from "../connection/LoadNotice";
import { SignaturePad } from "../handover/SignaturePad";
import { signaturePng, type Stroke } from "../handover/signaturePng";
import { Button } from "../shared/Button";
import { Icon } from "../shared/Icon";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";
import { needsSigningCode, useSigningCode } from "./SigningCode";

// MediLab keeps a signature of at most 1 MiB; base64 takes four characters for every three bytes.
const MAX_BASE64 = 4 * Math.ceil((1024 * 1024) / 3);
const PICKED_QUALITY = 0.6;

type Step = "reading" | "drawing";

/** The signature the person keeps, which their signatures copy and documents print: drawn in the app's signature box
 * or picked from the phone. Keeping a new one needs a code of their signing authenticator, which is set up on the
 * web. */
export function MySignatureScreen() {
  const t = useT();
  const { call } = useSession();
  const { load, setLoad, reload } = useRecord<MySignature>("/me/signature");
  const { problem, busy, run } = useAction();
  const code = useSigningCode();
  const [step, setStep] = useState<Step>("reading");
  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const [pad, setPad] = useState({ width: 0, height: 0 });
  const [picked, setPicked] = useState<{ image: string; type: string } | null>(null);
  const [tooLarge, setTooLarge] = useState(false);

  function keep(image: string) {
    void run(async () => {
      try {
        const kept = await call<MySignature>("/me/signature", { method: "PUT", body: { image } });
        if (kept) {
          setLoad({ state: "ready", value: kept });
        }
        setStrokes([]);
        setPicked(null);
        setStep("reading");
      } catch (error) {
        if (needsSigningCode(error)) {
          code.ask(() => keep(image));
          return;
        }
        throw error;
      }
    });
  }

  async function pick() {
    setTooLarge(false);
    const chosen = await launchImageLibraryAsync({ mediaTypes: ["images"], base64: true, quality: PICKED_QUALITY });
    const asset = chosen.canceled ? null : chosen.assets[0];
    if (!asset?.base64) {
      return;
    }
    if (asset.base64.length > MAX_BASE64) {
      setTooLarge(true);
      return;
    }
    setPicked({ image: asset.base64, type: asset.mimeType ?? "image/jpeg" });
  }

  const mine = load.state === "ready" ? load.value : null;
  const failure = <ActionProblem problem={problem?.load ?? null} gone="" onRetry={() => problem?.retry()} />;
  return (
    <Screen title={t("signature.title")} scrollEnabled={step !== "drawing"}>
      <LoadNotice load={load} gone="" onRetry={reload} />
      {mine && !mine.has_authenticator && (
        <View style={styles.notice} accessibilityRole="alert" testID="signature-no-authenticator">
          <Icon name="shield-alert-outline" color={colors.warning} />
          <Text style={[shared.text, styles.noticeText]}>{t("signature.noAuthenticator")}</Text>
        </View>
      )}
      {mine && step === "reading" && (
        <Sheet title={t("signature.current")}>
          {mine.image ? (
            <Image
              accessibilityLabel={t("signature.current")}
              source={{ uri: `data:image/png;base64,${mine.image}` }}
              style={styles.image}
              resizeMode="contain"
              testID="signature-current"
            />
          ) : (
            <Text style={shared.detail} testID="signature-none">
              {t("signature.none")}
            </Text>
          )}
          {picked && (
            <>
              <Text style={shared.label}>{t("signature.picked")}</Text>
              <Image
                accessibilityLabel={t("signature.picked")}
                source={{ uri: `data:${picked.type};base64,${picked.image}` }}
                style={styles.image}
                resizeMode="contain"
                testID="signature-picked"
              />
              <Button
                label={t("signature.keep")}
                icon="content-save-outline"
                tone="primary"
                onPress={() => keep(picked.image)}
                disabled={busy}
                testID="signature-keep-picked"
              />
              <Button label={t("signature.cancel")} onPress={() => setPicked(null)} />
            </>
          )}
          {tooLarge && (
            <Text accessibilityRole="alert" style={shared.error}>
              {t("signature.tooLarge")}
            </Text>
          )}
          {failure}
          {!picked && mine.has_authenticator && (
            <>
              <Button
                label={t("signature.draw")}
                icon="draw-pen"
                tone="primary"
                onPress={() => setStep("drawing")}
                testID="signature-draw"
              />
              <Button label={t("signature.pick")} icon="image-outline" onPress={pick} testID="signature-pick" />
            </>
          )}
        </Sheet>
      )}
      {mine && step === "drawing" && (
        <Sheet title={t("signature.draw")}>
          <Text style={shared.text}>{t("signature.drawHint")}</Text>
          <SignaturePad label={t("signature.draw")} strokes={strokes} onDraw={setStrokes} onLayout={setPad} />
          {failure}
          <Button
            label={t("signature.keep")}
            icon="content-save-outline"
            tone="primary"
            onPress={() => keep(signaturePng(strokes, pad.width, pad.height))}
            disabled={busy || !strokes.length}
            testID="signature-keep-drawn"
          />
          <View style={styles.row}>
            <View style={styles.slot}>
              <Button label={t("signature.clear")} icon="eraser" onPress={() => setStrokes([])} disabled={!strokes.length} />
            </View>
            <View style={styles.slot}>
              <Button label={t("signature.cancel")} onPress={() => setStep("reading")} />
            </View>
          </View>
        </Sheet>
      )}
      {code.sheet}
    </Screen>
  );
}

const styles = StyleSheet.create({
  notice: {
    flexDirection: "row",
    gap: space.sm,
    padding: space.md,
    borderRadius: radius.surface,
    borderWidth: 1,
    borderColor: colors.warning,
    backgroundColor: colors.warningSoft,
  },
  noticeText: { flex: 1 },
  image: {
    width: "100%",
    height: 140,
    borderRadius: radius.surface,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  row: { flexDirection: "row", gap: space.sm },
  slot: { flex: 1 },
});
