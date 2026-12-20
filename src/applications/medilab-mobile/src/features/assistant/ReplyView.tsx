import { ActivityIndicator, StyleSheet, Text, View } from "react-native";

import type { AssistantRecord, AssistantSign } from "../../api";
import { useT } from "../../locale";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { Icon } from "../shared/Icon";
import { ActionCard } from "./ActionCard";
import { blocksOf, stepLabel, summarized, type StepGroup } from "./blocks";
import { GuideCard } from "./GuideCard";
import { LimitBlock } from "./LimitBlock";
import { QuestionBlock } from "./QuestionBlock";
import type { PersonMessage, Reply } from "./reducer";
import { ReplyText } from "./ReplyText";
import { SignCard } from "./SignCard";

const PLAN_ICONS = { pending: "circle-outline", in_progress: "progress-clock", completed: "check-circle" } as const;

/** A reply of the assistant: its plan as a checklist, then its texts, its steps as one muted line, its changes, its
 * documents to sign, its guides to where something is done, the limit it stopped at and its questions, and what went
 * wrong; while it is under way, what it is doing. */
export function ReplyView({
  reply,
  records,
  shownBefore,
  open,
  given,
  sending,
  deciding,
  onAnswer,
  onWrite,
  onDecide,
  onSign,
}: Readonly<{
  reply: Reply;
  records: AssistantRecord[];
  shownBefore: AssistantRecord[];
  open: boolean;
  given: PersonMessage | null;
  sending: boolean;
  deciding: number | null;
  onAnswer: (text: string, records: AssistantRecord[]) => void;
  onWrite: () => void;
  onDecide: (actionId: number, verb: "do" | "wait", acknowledged: number[], chosen?: number[]) => void;
  onSign: (sign: AssistantSign) => void;
}>) {
  const t = useT();
  const blocks = blocksOf(reply, records, shownBefore);
  const status = reply.phase === "thinking" || reply.phase === "writing" ? reply.phase : null;
  return (
    <View testID={`reply-${reply.id}`} style={styles.reply}>
      {reply.plan.length > 0 && (
        <View style={styles.plan}>
          {reply.plan.map((step, index) => (
            <View key={index} style={styles.planStep}>
              <Icon
                name={PLAN_ICONS[step.state] ?? "circle-outline"}
                size={18}
                color={step.state === "completed" ? colors.success : colors.textMuted}
              />
              <Text style={[shared.text, styles.planText, step.state === "completed" && styles.completed]}>{step.title}</Text>
            </View>
          ))}
        </View>
      )}
      {blocks.map((block) => {
        if ("text" in block) {
          return <ReplyText key={block.key} text={block.text} records={block.records} />;
        }
        if ("steps" in block) {
          return <Steps key={block.key} steps={block.steps} />;
        }
        if ("action" in block) {
          return (
            <ActionCard
              key={block.key}
              action={block.action}
              busy={deciding === block.action.id}
              sending={sending}
              onDecide={(verb, acknowledged, chosen) => onDecide(block.action.id, verb, acknowledged, chosen)}
            />
          );
        }
        if ("sign" in block) {
          return <SignCard key={block.key} sign={block.sign} onSign={onSign} />;
        }
        if ("guide" in block) {
          return <GuideCard key={block.key} guide={block.guide} />;
        }
        if ("limit" in block) {
          return <LimitBlock key={block.key} limit={block.limit} />;
        }
        return (
          <QuestionBlock
            key={block.key}
            question={block.question}
            open={open}
            given={given}
            onAnswer={onAnswer}
            onWrite={onWrite}
          />
        );
      })}
      {status && (
        <View style={styles.status}>
          <ActivityIndicator size="small" color={colors.primary} />
          <Text style={shared.detail}>{t(`assistant.${status}`)}</Text>
        </View>
      )}
      {!!reply.error && (
        <Text accessibilityRole="alert" style={shared.error}>
          {reply.error}
        </Text>
      )}
    </View>
  );
}

// The steps of a reply in one muted line: the step under way, or, once they are done, what they did.
function Steps({ steps }: Readonly<{ steps: StepGroup[] }>) {
  const running = steps.find((step) => step.state === "running");
  return (
    <View style={styles.status}>
      {running ? (
        <ActivityIndicator size="small" color={colors.textMuted} />
      ) : (
        <Icon name="check" size={16} color={colors.textMuted} />
      )}
      <Text style={[shared.detail, styles.steps]} numberOfLines={2}>
        {running ? stepLabel(running) : summarized(steps)}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  reply: { gap: space.sm },
  plan: { gap: space.xs },
  planStep: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  planText: { flex: 1 },
  completed: { color: colors.textMuted, textDecorationLine: "line-through" },
  status: { flexDirection: "row", alignItems: "center", gap: space.sm },
  steps: { flex: 1 },
});
