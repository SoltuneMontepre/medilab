# Bedrock models

The models of Amazon Bedrock that the [assistant](../specs/assistant.md#calling-bedrock)'s key reaches from `ap-southeast-1`, read from Bedrock's own lists on 2026-12-08 with the key of the Doppler `dev` config. The lists change as AWS adds and retires models; run the two calls of [Reading the lists](#reading-the-lists) to read them again.

Every model below is called through an inference profile, by the profile's id; only Claude Sonnet 5 also takes its bare model id.

## Inference profiles

The profiles of Amazon and Anthropic models, all active. A `global.` profile may process a request in any region; an `apac.` profile stays in Asia Pacific.

| Profile id | Model |
| --- | --- |
| `apac.amazon.nova-micro-v1:0` | Amazon Nova Micro |
| `apac.amazon.nova-lite-v1:0` | Amazon Nova Lite |
| `apac.amazon.nova-pro-v1:0` | Amazon Nova Pro |
| `global.amazon.nova-2-lite-v1:0` | Amazon Nova 2 Lite |
| `global.anthropic.claude-haiku-4-5-20251001-v1:0` | Claude Haiku 4.5 |
| `global.anthropic.claude-haiku-5-5` | Claude Haiku 5.5 |
| `global.anthropic.claude-sonnet-4-5-20250929-v1:0` | Claude Sonnet 4.5, which Bedrock lists as legacy |
| `global.anthropic.claude-sonnet-4-6` | Claude Sonnet 4.6 |
| `global.anthropic.claude-sonnet-5` | Claude Sonnet 5 |
| `global.anthropic.claude-sonnet-5-5` | Claude Sonnet 5.5 |
| `global.anthropic.claude-opus-4-5-20251101-v1:0` | Claude Opus 4.5 |
| `global.anthropic.claude-opus-4-6-v1` | Claude Opus 4.6 |
| `global.anthropic.claude-opus-4-7` | Claude Opus 4.7 |
| `global.anthropic.claude-opus-4-8` | Claude Opus 4.8 |
| `global.anthropic.claude-opus-5` | Claude Opus 5 |
| `global.anthropic.claude-opus-5-5` | Claude Opus 5.5 |
| `global.anthropic.claude-fable-5` | Claude Fable 5 |
| `global.anthropic.claude-fable-5-1` | Claude Fable 5.1 |
| `global.anthropic.claude-fable-5-2` | Claude Fable 5.2 |
| `apac.anthropic.claude-3-haiku-20240307-v1:0` | Claude 3 Haiku |
| `apac.anthropic.claude-3-sonnet-20240229-v1:0` | Claude 3 Sonnet |
| `apac.anthropic.claude-3-5-sonnet-20240620-v1:0` | Claude 3.5 Sonnet |
| `apac.anthropic.claude-3-5-sonnet-20241022-v2:0` | Claude 3.5 Sonnet v2 |

## Models of other providers

Bedrock lists these text models in the region as well, each through an inference profile. Their profile ids were not read, and none was called.

| Provider | Model ids |
| --- | --- |
| Amazon | `amazon.ergo-1.0` |
| OpenAI | `openai.gpt-5.4`, `openai.gpt-5.5`, `openai.gpt-5.6-luna`, `openai.gpt-5.6-sol`, `openai.gpt-5.6-terra`, `openai.gpt-6-luna`, `openai.gpt-6-sol`, `openai.gpt-6-astra`, `openai.gpt-6.1-sol`, `openai.gpt-6.1-terra`, `openai.gpt-6.2-sol`, `openai.gpt-6.2-astra` |
| xAI | `xai.grok-4.6`, `xai.grok-4.7` |
| Moonshot AI | `moonshotai.kimi-k3`, `moonshotai.kimi-k3.1` |
| Z.AI | `zai.glm-5.3`, `zai.glm-5.4` |

## Models of other regions

Qwen, DeepSeek, Mistral and Meta Llama models are not listed in `ap-southeast-1`. Bedrock lists them on demand in `ap-northeast-1`, `ap-south-1`, `us-west-2` and `us-east-1`, so calling one means a second region for that model.

| Provider | Model ids listed in `ap-northeast-1` |
| --- | --- |
| Qwen | `qwen.qwen3-32b-v1:0`, `qwen.qwen3-next-80b-a3b`, `qwen.qwen3-235b-a22b-2507-v1:0`, `qwen.qwen3-vl-235b-a22b`, `qwen.qwen3-coder-30b-a3b-v1:0`, `qwen.qwen3-coder-480b-a35b-v1:0` |
| DeepSeek | `deepseek.v3-v1:0`, `deepseek.v3.2` |
| Mistral | `mistral.ministral-3-3b-instruct`, `mistral.ministral-3-8b-instruct`, `mistral.ministral-3-14b-instruct`, `mistral.magistral-small-2509`, `mistral.mistral-large-3-675b-instruct`, `mistral.devstral-2-123b` |

## Models called

| Profile | Call | Result |
| --- | --- | --- |
| `global.amazon.nova-2-lite-v1:0` | Converse, one question in Vietnamese | Answered in Vietnamese in 1.4 seconds, 64 tokens in and 113 out |
| `global.amazon.nova-2-lite-v1:0` | Converse with two tools and the message `giao viec lau ban cho nguyes van a, han ngay mai 10h` | Called the lookup tool for a person with the name as typed, in 0.9 seconds, 1,011 tokens in and 40 out |
| `global.anthropic.claude-haiku-4-5-20251001-v1:0` | The assistant's own calls | In use |
| `qwen.qwen3-32b-v1:0`, `qwen.qwen3-next-80b-a3b`, `qwen.qwen3-235b-a22b-2507-v1:0` in `ap-northeast-1` | The same two Converse calls | Refused with 403: AWS answers that the account is still being verified, so no Qwen model was called |

The two calls of Nova 2 Lite show that the key reaches it from `ap-southeast-1` and that it calls a tool. They say nothing of how well it chooses among the assistant's operations.

## Reading the lists

Both calls take the key as a bearer token and are read with `doppler run --project medilab --config dev`, so the key is never shown:

- `GET https://bedrock.<region>.amazonaws.com/inference-profiles` lists the profiles the key may call from the region.
- `GET https://bedrock.<region>.amazonaws.com/foundation-models` lists the models of the region and whether each is called on demand or through a profile.

## Related documents

- [Assistant](../specs/assistant.md)
- [Secrets](../infrastructure/secrets.md)
