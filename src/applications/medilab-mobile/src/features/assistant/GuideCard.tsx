import { StyleSheet, Text, View } from "react-native";

import type { AssistantGuide } from "../../api";
import type { MessageKey } from "../../i18n";
import { useT } from "../../locale";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { Icon } from "../shared/Icon";
import { RecordChip } from "./RecordChip";

// Why the person cannot do it now, by the reason the guide gives.
const BLOCKED: Record<string, MessageKey> = {
  no_screen: "assistant.guide.no_screen",
  hidden: "assistant.guide.hidden",
  not_now: "assistant.guide.not_now",
  read_only: "assistant.guide.read_only",
};

/** Where on MediLab's screens the person does what the assistant cannot do for them, as the web's card of where it is
 * done: what they want, the record as its chip, which opens it when the app shows it, what to do instead in its
 * state, the steps there, and why they cannot do it now when they cannot. */
export function GuideCard({ guide }: Readonly<{ guide: AssistantGuide }>) {
  const t = useT();
  const blocked = !guide.reachable && BLOCKED[guide.reason];
  return (
    <View testID="assistant-guide" style={[shared.card, styles.card]}>
      <View style={styles.head}>
        <Icon name="sign-direction" size={20} color={colors.primary} />
        <Text style={[shared.label, styles.subject]}>{guide.subject}</Text>
      </View>
      {!!guide.record?.type && <RecordChip record={guide.record} />}
      {!!guide.instead && <Text style={shared.text}>{guide.instead}</Text>}
      {(guide.steps ?? []).map((step, index) => (
        <View key={index} style={styles.step}>
          <Text style={[shared.text, styles.number]}>{`${index + 1}.`}</Text>
          <Text style={[shared.text, styles.stepText]}>{step.label}</Text>
        </View>
      ))}
      {blocked && (
        <View style={styles.step}>
          <Icon name="cancel" size={16} color={colors.textMuted} />
          <Text style={[shared.detail, styles.stepText]}>{t(blocked)}</Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: space.sm },
  head: { flexDirection: "row", alignItems: "center", gap: space.sm },
  subject: { flex: 1 },
  step: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  number: { minWidth: 20, color: colors.textMuted },
  stepText: { flex: 1 },
});
