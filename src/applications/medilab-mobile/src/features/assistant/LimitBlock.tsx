import { StyleSheet, Text, View } from "react-native";

import type { AssistantLimit } from "../../api";
import type { MessageKey } from "../../i18n";
import { useT } from "../../locale";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { Icon, type IconName } from "../shared/Icon";

type RequestState = NonNullable<AssistantLimit["request"]>["state"];

const REQUESTS: Record<RequestState, { icon: IconName; color: string; text: MessageKey }> = {
  requested: { icon: "clock-outline", color: colors.textMuted, text: "assistant.limit.requested" },
  granted: { icon: "check-circle", color: colors.success, text: "assistant.limit.granted" },
  declined: { icon: "cancel", color: colors.textMuted, text: "assistant.limit.declined" },
};

/** A daily limit of the assistant the turn reached, as the web's block: MediLab's sentence and, for the person's own
 * limit, how their request for more of the day stands. */
export function LimitBlock({ limit }: Readonly<{ limit: AssistantLimit }>) {
  const t = useT();
  const request = limit.scope === "person" && limit.request ? REQUESTS[limit.request.state] : undefined;
  return (
    <View testID="assistant-limit" style={styles.block}>
      <View style={styles.row}>
        <Icon name="gauge" size={18} color={colors.warning} />
        <Text style={[shared.text, styles.text]}>{limit.message}</Text>
      </View>
      {request && (
        <View style={styles.row}>
          <Icon name={request.icon} size={16} color={request.color} />
          <Text style={[shared.detail, styles.text]}>{t(request.text)}</Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  block: { gap: space.xs },
  row: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  text: { flex: 1 },
});
