# AI providers

The API reads resumes, judges skills, translates terms and writes plans with a language model. All of it
goes through `apps/api/app/llm.py`, and one setting picks the model.

| `LLM_PROVIDER`     | Where the model runs                                                                      | Resume text goes to                 |
| ------------------ | ----------------------------------------------------------------------------------------- | ----------------------------------- |
| `ollama` (default) | This machine, through Ollama (`LLM_MODEL`, default `qwen3.5:4b`)                          | Nowhere else                        |
| `openrouter`       | OpenRouter's providers (`OPENROUTER_MODEL`, default `baidu/ernie-5.5-flash-preview:free`) | OpenRouter and the model's provider |
| `groq`             | Groq's free plan (`GROQ_MODEL`, default `openai/gpt-oss-120b`); the public demo uses this | Groq                                |

With `openrouter` or `groq`, Ollama answers whenever the hosted model fails, for example after the free
daily limit (`OLLAMA_FALLBACK=true`, the default). A job that used Ollama is recorded as Ollama's, so its
saved skill judgements aren't reused for the hosted model.

## Setting up Groq

OpenRouter stopped offering a free model that supports structured outputs without training on prompts in
December 2026, so the demo moved to Groq.

1. Create an account at https://console.groq.com.
2. In Settings, Data Controls, turn on **Global ZDR** (or at least **Inference APIs ZDR**), so Groq keeps
   no inputs or outputs. Without it Groq may keep them for up to 30 days for reliability checks.
3. Create a key at https://console.groq.com/keys and put it in `apps/api/.env` as `GROQ_API_KEY`. Never
   commit it.
4. Set `LLM_PROVIDER=groq` and restart the API.

The free plan allows about 30 requests and 8,000 tokens a minute and 1,000 requests a day per model.
Reading one resume takes about 4,000 tokens, so the client waits out a rate limit (up to 60 seconds,
three times) before the job fails. Strict mode needs every object in a schema to close its properties
and require them all; the client rewrites each schema that way, and optional fields stay nullable.

## Setting up OpenRouter

1. Create an account at https://openrouter.ai.
2. In https://openrouter.ai/settings/privacy, turn off every option that lets providers train on or
   publish prompts, for both paid and free models. Leave input and output logging off.
3. Create a key at https://openrouter.ai/settings/keys and put it in `apps/api/.env` as
   `OPENROUTER_API_KEY`. Never commit it.
4. Set `LLM_PROVIDER=openrouter` in `apps/api/.env` and restart the API.

## Privacy

- Groq's [services agreement](https://console.groq.com/docs/legal/services-agreement) (section 4.2, last
  modified 22 June 2026) doesn't let it train on inputs or outputs without permission. By default it keeps
  neither, but it [may log them](https://console.groq.com/docs/your-data) for up to 30 days, or longer if
  the law requires, to fix errors or investigate abuse, on servers in the United States. Zero Data
  Retention turns that logging off. These terms were read on 22 December 2026.
- **Keep Zero Data Retention on for the demo's Groq account.** The privacy policy and the agreement say it
  is on, as the owner confirmed on 22 December 2026, and the API can't check it. Before turning it off,
  change both texts and `POLICY_DATE`.
- Every OpenRouter request sets `provider.data_collection` to `deny`, so it goes only to providers that, by
  OpenRouter's records, don't collect or train on prompts. This holds even if the account setting is changed.
- OpenRouter doesn't store prompts unless input/output logging is turned on. It keeps request metadata
  (token counts, timing), not content.
- Providers keep prompts for their own reasons, such as abuse checks. OpenRouter lists each provider's
  retention at https://openrouter.ai/docs/guides/privacy/provider-logging. Baidu, which serves the
  default model, doesn't train on prompts but keeps them for an unstated period, on servers in China.
- The agreement screen names the provider from `LLM_PROVIDER` (`apps/api/app/consent.py`). The privacy
  policy (`apps/web/src/content/legal.ts`) and the store privacy answers name Groq, so change both by hand
  before a release that uses another one.
- Resume text is never logged by the API, on any provider.

## Limits of the free models

- 20 requests a minute, and 50 a day until $10 of credits has been bought once, then 1,000 a day. The
  limit is per account, so it is shared by everyone using the app. One analysis makes several requests.
- Free models can be withdrawn or start charging, especially previews.
- Some models always reason before answering. ERNIE 5.5 Flash Preview reasons at high effort on every
  request, which adds time that the listed speed doesn't show. Reasoning isn't returned, and the output
  limit is 32,768 tokens so it can't crowd out the answer.

## Measured

On 2026-11-13, with a made-up one-page data analyst resume, the real prompts, Ollama on an RTX 4070
laptop GPU, and the free tier of OpenRouter:

|                          | Ollama `qwen3.5:4b`                                                        | ERNIE 5.5 Flash Preview                                                                                                                             |
| ------------------------ | -------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| Reading the resume       | 20–29 s once loaded (3 runs); 78 s on the first run of the day             | 17–35 s (3 runs)                                                                                                                                    |
| Judging 14 job skills    | 12 s (1 run)                                                               | 5 s (1 run)                                                                                                                                         |
| Skills found             | 11: the resume's skills line                                               | 19: the same 11, plus 8 shown in the duties (SciPy, Prophet, QGIS, Streamlit, data modeling, data visualization, mentoring, data literacy training) |
| Judgements that differed | Stakeholder communication: no. Data modeling: partly. Machine learning: no | Stakeholder communication: yes. Data modeling: yes. Machine learning: partly                                                                        |

ERNIE's judgements match the resume better (it presented findings to a council committee, documented a
data model and forecast with Prophet). Speed is about the same once Ollama's model is loaded; ERNIE's
time depends on load at Baidu. Requests went to Baidu with `data_collection: deny`, so the policy
filter doesn't rule it out.

## Changing the model

Any OpenRouter model whose provider supports structured outputs works: set `OPENROUTER_MODEL`. Gemma 4
26B (free) doesn't: its only provider takes plain JSON mode, so requests are refused with "No endpoints
found that can handle the requested parameters". Check the provider's data policy too, because requests
to providers that may collect data are refused.
