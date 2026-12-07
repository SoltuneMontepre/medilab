import { router } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { ApiError, UnreachableError } from "../../api";
import { LOCALES } from "../../i18n";
import { useT } from "../../locale";
import { ASSISTANT_MODULE, usePerson, type Person } from "../../person";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, fontSize, radius, space } from "../../theme";
import { LoadNotice } from "../connection/LoadNotice";
import { Unreachable } from "../connection/Unreachable";
import { Avatar } from "../shared/Avatar";
import { Button } from "../shared/Button";
import { LinkRow } from "../shared/LinkRow";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";

/** The person's account: who they are, the server, the assistant when it is installed, the notification settings, their
 * signature, the language and signing out. */
export function AccountScreen() {
  const t = useT();
  const { load, reload } = usePerson();
  return (
    <Screen title={t("tabs.account")} tab>
      <LoadNotice load={load} gone="" onRetry={reload} />
      <Account person={load.state === "ready" ? load.value : null} />
    </Screen>
  );
}

function Account({ person }: Readonly<{ person: Person | null }>) {
  const t = useT();
  const session = useSession();
  const [refusal, setRefusal] = useState<string | null>(null);
  const [unreachable, setUnreachable] = useState(false);

  async function signOut() {
    setRefusal(null);
    setUnreachable(false);
    try {
      await session.signOut();
    } catch (error) {
      if (error instanceof UnreachableError) {
        setUnreachable(true);
      } else if (error instanceof ApiError) {
        setRefusal(error.message);
      } else {
        throw error;
      }
    }
  }

  return (
    <Sheet>
      {person && (
        <View style={styles.person}>
          <Avatar name={person.me.name} size={48} />
          <View style={styles.personText}>
            <Text style={shared.heading}>{person.me.name}</Text>
            <Text style={shared.detail}>{[person.me.department, person.me.login].filter(Boolean).join(" · ")}</Text>
          </View>
        </View>
      )}
      <View style={styles.divided}>
        <Text style={shared.detail}>{t("menu.server")}</Text>
        <Text style={shared.label}>{session.serverUrl}</Text>
      </View>
      <View style={styles.divided}>
        {person?.modules.includes(ASSISTANT_MODULE) && (
          <LinkRow icon="robot-outline" label={t("menu.assistant")} testID="menu-assistant" onPress={() => router.push("/assistant")} />
        )}
        <LinkRow
          icon="bell-cog-outline"
          label={t("menu.notificationSettings")}
          testID="menu-notification-settings"
          onPress={() => router.push("/notification-settings")}
        />
        <LinkRow
          icon="draw-pen"
          label={t("menu.mySignature")}
          testID="menu-my-signature"
          onPress={() => router.push("/my-signature")}
        />
      </View>
      <View style={[styles.divided, styles.language]}>
        <Text style={shared.label}>{t("menu.language")}</Text>
        <View style={styles.languages} accessibilityRole="radiogroup">
          {LOCALES.map((locale) => {
            const chosen = session.language === locale;
            return (
              <Pressable
                key={locale}
                accessibilityRole="radio"
                accessibilityState={{ checked: chosen }}
                testID={`menu-language-${locale}`}
                hitSlop={6}
                style={[styles.pill, chosen && styles.pillChosen]}
                onPress={() => session.setLanguage(locale)}
              >
                <Text style={[styles.pillText, chosen && styles.pillTextChosen]}>{t(`language.${locale}`)}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>
      {unreachable && <Unreachable onRetry={signOut} />}
      {refusal && (
        <Text accessibilityRole="alert" style={shared.error}>
          {refusal}
        </Text>
      )}
      <Button label={t("signOut.submit")} icon="logout" onPress={signOut} testID="sign-out" />
    </Sheet>
  );
}

const styles = StyleSheet.create({
  person: { flexDirection: "row", alignItems: "center", gap: space.md },
  personText: { flex: 1, gap: 2 },
  divided: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border, paddingTop: space.md, gap: 2 },
  language: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: space.md },
  languages: { flexDirection: "row", gap: space.sm },
  pill: {
    minHeight: 36,
    justifyContent: "center",
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    paddingHorizontal: space.md,
  },
  pillChosen: { backgroundColor: colors.primary, borderColor: colors.primary },
  pillText: { fontSize: fontSize.base, color: colors.textSecondary },
  pillTextChosen: { color: colors.textOnPrimary, fontWeight: "600" },
});
