## 14. Pricing and token counts checked against real sessions (10 Dec 2026)

Real `claude -p` sessions (Claude Code 2.1.345); the counter's price for each one set against the cost Claude Code itself recorded for it (`costUSD`, list prices). Scripts and raw output were kept outside the repo; about $2.90 of usage in all (138 runs).

| Case | What ran | Counter | Claude Code |
|---|---|---|---|
| Fast mode, Opus 5.5 | 1 request, `speed: "fast"` logged | $0.0336996 | $0.0336996 |
| Fast mode, Fable 5.2 | 1 request | $0.1311360 | $0.1311360 |
| Web search, Haiku 5.5 | 1 search | $0.0128257 | $0.0128257 |
| Haiku 5.5, prompts over 100,000 tokens | 2 requests of about 139,000 | $0.1439814 | $0.1439815 |
| The same session after `/compact` | the compaction request is in no log row | $0.2353183 | $0.2353183 |
| Advisor: Sonnet 5.5 with an Opus 5.5 advisor | 1 response, 2 models | $0.0125156 + $0.0293960 | $0.0125156 + $0.0293960 |

- **Web search found a gap, now fixed.** Claude Code runs WebSearch as a request of its own that is in no log row; before the fix the counter was exactly $0.01 short per search. It now takes the search count (and thinking tokens) from Claude Code's own totals.
- **Advisor.** The advisor's tokens are only in `usage.iterations` (an `advisor_message` entry naming its model), not in the response's top-level usage, so without the split they would be missed.
- **Refusal fallback.** Per the docs every iteration entry names its model, the top-level usage covers only the model that answered, and a refusal before any output is billed only in the bio, frontier_llm and reasoning_extraction categories. The counter now charges $0 (tokens kept) for one in any other category, and prices one with no category logged as billed, saying so.
- **`count --exact`.** The real `anthropic` package (2.20.0) posts to `/v1/messages/count_tokens` with the model and the text as one user message; the counter now takes off the few tokens of message framing by also counting one character.

**Tokens of text a model reads.** Each sample was sent as one prompt, minus a run without it. Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2 and Opus 4.8 counted every sample identically; Haiku 4.5 and Sonnet 4.6 counted identically to each other and needed 11 to 28% fewer tokens. On 47 samples (15 code, 8 JSON, 10 prose, 14 command output), characters per token on the current tokenizer:

| Kind | Pooled | 10th-90th percentile | Leave-one-out mean error |
|---|---|---|---|
| JSON | 2.02 | 1.95-2.05 | 3.4% |
| Prose | 2.68 | 2.23-2.85 | 8.4% |
| Code | 2.38 | 1.62-2.84 | 14.9% |
| Command output | 1.95 | 1.56-2.73 | 19.2% |

Paths, `ls` listings and lookup tables split into short tokens, which is most of the spread. Judging the kind from the content gave 10.8% mean error against 11.8% from the file type and about 17% for one rate for everything (roughly the old 2.25 built-in). A fit on character classes did worse (18% leave-one-out) and was dropped. On three files of this repo `count` was 7.0%, 3.4% and 3.8% high. Claude Code's Read tool adds 1.88 tokens per line plus 128 per read (within 2.5% on four files).

