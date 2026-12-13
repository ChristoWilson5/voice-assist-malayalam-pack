# 03 — Evaluation Plan: Prove It on a Real Sermon Before Anyone Trusts It Live

FLEURS numbers do not preach sermons. This plan measures the only thing that matters: **when the pastor says a reference, does the right verse card appear, quickly, and does nothing appear when he doesn't?**

## Test material to collect (Christo supplies, Joel runs)

1. **Primary test (required):** 5–10 minutes of a real Malayalam sermon from the **sound-desk feed** (line-in recording, not a phone in the room), 16 kHz mono WAV if possible (any WAV works; the harness resamples). Include at least 15 explicit spoken references across: Malayalam-script style ("മത്തായി ഒന്നാം അധ്യായം മൂന്നാം വാക്യം"), bare style ("യോഹന്നാൻ മൂന്ന് പതിനാറ്"), code-mixed English ("Matthew chapter one verse three"), a Psalm ("ഇരുപത്തിമൂന്നാം സങ്കീർത്തനം"), a range, and a verse-only follow-up after a book/chapter is established.
2. **Hard-negative test (required):** 10 minutes of Malayalam speech with **no** references: welcome, announcements, prayer, a worship song segment, casual conversation with numbers ("മൂന്ന് പേർ വന്നു"). Every card that fires here is a false trigger.
3. **Bilingual test (for bilingual mode):** 2–3 minutes alternating English and Malayalam, including at least 3 English-spoken references inside Malayalam speech.
4. **Stress test (optional):** the same primary sermon recorded on a phone from the congregation (room echo, distance). This is the worst case; desk-feed numbers are the ones that gate release.

## Ground truth labelling

For each recording, produce a simple table (CSV or Markdown) before running the app:

| t_start (s) | t_end (s) | Spoken reference (as said) | Expected card | Style |
|---|---|---|---|---|
| 42.1 | 45.0 | മത്തായി ഒന്നാം അധ്യായം മൂന്നാം വാക്യം | Matthew 1:3 | ml_script |
| 118.4 | 120.2 | John three sixteen | John 3:16 | code_mixed |
| … | … | … | … | … |

Labelling rules:
- "Explicit reference" = book + chapter + verse all spoken (in any language/script). These gate the recall threshold.
- Chapter-only mentions ("turn to Romans chapter 8") are labelled separately as context events; they should set context, not necessarily fire a verse card.
- Verse-only follow-ups ("അഞ്ചാം വാക്യം") count only when book+chapter context was established within the previous 60 s.
- Ambiguous or half-spoken references are labelled `unclear` and excluded from recall, but any card fired for them is still reviewed manually.

## How to run

Use the existing harness — no new tooling needed:

1. Replay each WAV through `run_wav_concurrent_replay` (the same concurrent two-thread path as live mic) with `--language ml` (and again with `--language bilingual` for the bilingual recording). The session JSONL log (`%LOCALAPPDATA%\VoiceAssistForVerseVIEW\logs\session-*.jsonl`) already records finals, matches, parse times, and top-rejected traces.
2. Score against ground truth:
   - **Reference recall** = explicit references with a correct confirmed card ÷ total explicit references.
   - **False triggers/hour** = confirmed cards with no corresponding spoken reference ÷ recording hours (hard-negative recording is the cleanest measure).
   - **Latency** = card time − reference speech-end time; report p50 and p95. The `final` events carry `tSpeechEnd` and decode timings to compute this.
   - **WER/CER** (secondary): transcribe the primary recording's reference sentences by hand (only the sentences containing references — ~20 sentences, 15 minutes of work) and compute WER/CER on those. This tells you whether misses are ASR errors or parser errors.
3. Classify every miss using the trace:
   - ASR garbled the book name → candidate confusions entry (see loop below).
   - ASR garbled a number word → check Manglish/script number coverage; add fixture.
   - ASR text was correct, parser rejected → inspect `topRejected` reason; parser fix or weights issue.
   - Endpointing split the reference across utterances → endpointer tuning (trailing silence, adaptive hint) or TokenStream window issue.

## Acceptance thresholds (gate for calling Malayalam "supported")

| Metric | Threshold | Notes |
|---|---|---|
| Explicit-reference recall (desk feed) | **≥ 90%** | Code-mixed subset reported separately; ≥ 80% acceptable for MVP if bilingual mode closes the gap |
| False triggers | **< 1 per hour** | On hard-negative + primary recordings combined; zero tolerance for Auto-Present until this passes twice |
| Final latency p95 | **< 2.5 s** after speech end | p50 target < 1.5 s, matching the English claim |
| Verse-only follow-up recall | ≥ 80% | Context carry-over is a headline feature; measure it |
| Hard-negative cards | **0** on the 10-min no-reference recording | Any firing here is a release blocker until explained |

If recall is 80–90% with misses concentrated in ASR book-name garbling, ship as "Malayalam (beta)" with Auto-Present defaulted off and mine confusions for a point release. Below 80%, Phase 2 (Whisper-ml refiner) or bilingual-by-default becomes the fix, not parser tweaks.

## Confusion-mining loop (how accuracy improves after release)

Your app already has the right mechanism; Malayalam just needs data:

1. From session logs, collect every final whose text contains a near-miss book name (edit distance small to a Malayalam alias, or a rejected hypothesis in `topRejected` with a plausible span).
2. Add entries to `lib/refparse/confusions.json` in the existing schema: `provisional: true`, `requiresSlot: true`, `latent: true`, `sessions: ["ml-<date>"]`, `speakers: ["<pastor-id>"]`, weight 0.6–0.85 by observed frequency.
3. Add a fixture to `test/corpus/fixtures.json` reproducing the exact ASR text and expected reference, plus a hard-negative twin (same garbled word in casual speech, expected `[]`) so the fix cannot over-fire.
4. Promote a confusion from provisional only after it appears across ≥2 sessions or ≥2 speakers — same discipline as your English entries.
5. The seed entries in this pack (`lib/confusions_ml_additions.json`, sessions `["ml-seed"]`) are starting guesses. Replace them with observed data; delete seeds that never occur.

## Test matrix

| Dimension | Values | Why |
|---|---|---|
| Audio path | Desk feed line-in (primary), WASAPI loopback, room phone recording | Desk feed is the deployment target; room mic is the stress case |
| Power | AC (required), battery-saver on | Your README already warns battery throttling adds latency; confirm ML mode degrades gracefully |
| Hardware | Quad-core/8 GB minimum spec; one older dual-core if available | RTF 0.057 leaves huge headroom, but bilingual mode + UI must still fit |
| Language mode | `ml`, `bilingual` (and `en` regression: existing English fixtures must still pass) | Malayalam support must not regress English |
| Speech style | Read references, conversational preaching, prayer (fast, emotional), singing | Singing/prayer are false-trigger factories; measure, don't assume |
| Parser corpus | `test/malayalam_fixtures.json` merged into `test/corpus/fixtures.json`; `node --test test/malayalam_numbers.test.js` | Text-level regression net independent of ASR |

## Reporting template (one page per test run)

```
Recording: <file>  Duration: <min>  Mode: ml|bilingual  Audio: desk|loopback|room
Explicit refs: <n>  Detected: <n>  Recall: <%>
Code-mixed refs: <n>  Detected: <n>  Recall: <%>
False triggers: <n>  (<n>/hr)  Worst offender: <text → card>
Latency p50/p95: <s>/<s>
Misses classified: ASR-book <n>, ASR-number <n>, parser <n>, endpointing <n>
New confusions proposed: <list>
Verdict: PASS / BETA / FAIL + next fix
```

Run this twice on two different Sundays (different sermons, ideally different preachers) before removing the beta label. One good Sunday is luck; two is evidence.
