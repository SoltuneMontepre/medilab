import { router } from "expo-router";
import { StyleSheet, Text, View } from "react-native";

import type { AssistantSign } from "../../api";
import { useT } from "../../locale";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { Badge } from "../shared/Badge";
import { Button } from "../shared/Button";
import { Icon } from "../shared/Icon";
import { signingPath } from "./records";

/** A document the person signs themselves, as the web's sign card: the assistant never signs. Sign opens the app's
 * signing screen of the document, where the person signs with the phone's signing confirmation; the app reports when
 * they come back, and the card shows whether the signature stands. A document the app cannot sign is signed on the web.
 * When something refuses the signature anyway, the card says what, lists what to set up first and opens My signature. */
export function SignCard({ sign, onSign }: Readonly<{ sign: AssistantSign; onSign: (sign: AssistantSign) => void }>) {
  const t = useT();
  const path = signingPath(sign);
  return (
    <View testID={`sign-${sign.action_id}`} style={[shared.card, styles.card]}>
      <View style={styles.head}>
        <Icon name="draw" size={20} color={colors.primary} />
        <Text style={[shared.label, styles.title]}>{sign.title}</Text>
        {sign.state === "done" && <Badge label={t("assistant.signed")} tone="success" />}
        {sign.state === "cancelled" && <Badge label={t("assistant.notSigned")} tone="muted" />}
      </View>
      {sign.blocked ? (
        <>
          <Text accessibilityRole="alert" style={styles.blocked}>
            {sign.blocked}
          </Text>
          {sign.needs.map((need) => (
            <Text key={need} style={shared.text}>
              {`• ${need}`}
            </Text>
          ))}
          {sign.needs.length > 0 && (
            <View style={styles.buttons}>
              <Button
                testID={`sign-${sign.action_id}-my-signature`}
                label={t("assistant.openMySignature")}
                compact
                onPress={() => router.push("/my-signature")}
              />
            </View>
          )}
        </>
      ) : (
        sign.state === "signing" &&
        (path ? (
          <View style={styles.buttons}>
            <Button
              testID={`sign-${sign.action_id}-open`}
              label={t("assistant.sign")}
              icon="draw"
              tone="primary"
              compact
              onPress={() => onSign(sign)}
            />
          </View>
        ) : (
          <Text style={shared.detail}>{t("assistant.signOnWeb")}</Text>
        ))
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: space.sm },
  head: { flexDirection: "row", alignItems: "center", gap: space.sm },
  title: { flex: 1 },
  blocked: { color: colors.warning },
  buttons: { flexDirection: "row", gap: space.sm },
});
