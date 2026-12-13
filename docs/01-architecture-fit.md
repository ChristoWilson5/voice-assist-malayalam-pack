# 01 — Architecture Fit: Malayalam ASR in the Existing Two-Pass Design

## The gap in one table

| Component | Current (v1.0.0-rc.2) | Malayalam change |
|---|---|---|
| Pass 1 ASR | sherpa-onnx streaming Zipformer-en, English hotwords, `modified_beam_search` | Add IndicConformer-ml int8 (`OfflineRecognizer.from_nemo_ctc`) as an alternative engine selected by `--language` |
| Endpointing | Zipformer endpoint rules + adaptive 0.4 s on complete-ref hint + 8 s cap split | Reuse utterance buffering; endpoint on trailing RMS silence (0.6–0.8 s), adaptive 0.4 s when a Malayalam complete-ref hint matches; same 8 s cap split |
| Pass 2 refiner | Parakeet-TDT int8 (en) or faster-whisper `small.en`/`base.en`, `language="en"` | In ML mode: skip English refiners on Malayalam-script finals. Optional Phase 2: Whisper-small-ml-v2 CT2 int8 refiner, deadline-skipped |
| Priority scheduling | `_PRIORITY_REF_RE` / `_COMPLETE_REF_HINT_RE` (English only) | Union with `ML_PRIORITY_RE` / `ML_COMPLETE_REF_HINT_RE` from `service/malayalam_asr.py` |
| Python→Node protocol | JSONL `ready/partial/final/level/telemetry/summary` (`schemas/python-to-node.schema.json`) | **Unchanged.** ML finals emit identical `final` events; model label string changes only |
| Node manager | `StreamAsrManager` spawns Python `--model-dir … --parakeet-dir … --refiner … --standby` | Add language state; spawn args per language; `getStatus()` gains `language` |
| Reference parser | RefParse v2, already Malayalam-capable at text level | No MVP change. Extend Manglish numbers 11–176 (`lib/malayalam_manglish_numbers.js`); seed ML confusions for review |
| Verse display | Reads VerseVIEW Primary/Secondary Bibles (Malayalam text already displays) | Unchanged |
| Model install | `scripts/download-models.js` `MODELS` array, SHA-256, offline USB copy | Add one `MODELS` entry (138 MB) + `tokens.txt`; same verification path |
| UI | Audio source picker, Start Listening, cards | Add language segmented control + model-missing state |

## Data flow (ML mode)

```
Mic / Line-in / WASAPI loopback
        │  200 ms frames, 16 kHz mono (existing capture + resample)
        ▼
HeadroomGain (existing AGC + -1 dBFS soft limiter)
        │
        ▼
Utterance buffer (existing: 2 s pre-roll, 8 s cap, lowest-energy split)
        │                                   │
        │ every ~1 s while speaking         │ on endpoint
        ▼                                   ▼
IndicConformer decode (buffer so far)   refine_q (existing, maxsize=2,
        │                                priority + deadline scheduling)
        ▼                                   │
partial JSONL (stable flag when         ▼
text stops changing)                IndicConformer decode (full utterance)
        │                                   │
        └──────────────┬────────────────────┘
                       ▼
        Node: handlePythonMessage (unchanged)
                       ▼
        ContextEngine → RefParse v2 (already Malayalam-capable)
                       ▼
        Verse cards → VerseVIEW remote control (unchanged)
```

Nothing downstream of `emit()` changes. That is the whole point: the parser, dedupe, speculative-preview guardrails, and VerseVIEW client already do the right thing with Malayalam text — they have simply never received any.

## Language modes

### `en` (default, unchanged behaviour)
Existing Zipformer-en Pass 1 + Parakeet/Whisper-en Pass 2. Existing installs see zero change.

### `ml`
IndicConformer-ml is the only recognizer. Endpointing is RMS-based (see below) because there is no streaming Pass 1 to drive endpoint detection. Finals only go through the existing queue; English refiners are skipped for Malayalam-script text (they would only garble it). English words inside Malayalam speech arrive transliterated (e.g. "Matthew" → മത്തായി) and are handled by the Malayalam aliases.

### `bilingual`
For services that alternate English and Malayalam (common in UK Malayalam churches: English announcements, Malayalam sermon, or vice versa).

- The same utterance buffer is decoded by **both** engines. IndicConformer costs RTF ≈ 0.057, so the second decode adds roughly 0.5 s of CPU per 8 s utterance spread over the decode — negligible next to the English pipeline.
- Both transcripts are emitted as finals with their own `rawText`; Node already computes `estimateEnglishness` and flags `lowEnglishness`. Route as follows: if the ML transcript contains Malayalam script, process it; process the English transcript only if it is not Malayalam-script and Englishness is not low. If both produce the same reference, ContextEngine smart-dedupe (20 s window) already collapses duplicates.
- CPU budget: worst case per 8 s utterance ≈ English pipeline (existing, ~1.5 s wall on AC power per README) + ML decode (~0.5 s CPU). On the quad-core target this fits inside the existing deadline scheduler, which already skips low-priority Pass-2 work when the queue is tight. If CPU pressure appears, the ML decode is the cheap one to keep; it is never the bottleneck.
- False-trigger guard: your bilingual-safe testing already claims 0 false triggers/hr on non-English spans for the English engine. Bilingual mode must re-prove that with both engines live — the evaluation plan includes a hard-negative hour of Malayalam casual speech and worship.

## Pseudo-streaming partials

IndicConformer is non-streaming (offline CTC), but at RTF 0.057 re-decoding is cheap enough to fake streaming:

- While an utterance is in progress, decode the buffer-so-far every 5 frames (1 s). An 8 s buffer costs ~0.46 s of CPU at 2 threads; spread over 1 s intervals this is a background load, not a stall. Use 4 threads for the ML recognizer if available and the cost drops further.
- Emit each interim decode as a `partial` event. Mark `stable: true` only when the text is unchanged across two consecutive decodes (or the trailing words stop changing) — this matches your existing speculative-preview rule that partials project only when `stable` and speculation is allowed. `MalayalamPartialDecoder` in `service/malayalam_asr.py` implements exactly this.
- On endpoint, decode the full utterance once more and emit `final`. If the final text equals the last stable partial, Node's provisional reconciliation already handles the confirm/flip accounting.

Expected user experience: Malayalam words appear in the transcript pane roughly 1–1.5 s behind speech, verse cards confirm within ~2 s of the reference being completed. Slightly behind the English pipeline's ~1.5 s, well inside what a congregation notices.

## Endpointing options

**Default (recommended for MVP): reuse your own machinery.**
`RmsEndpointer` (in `service/malayalam_asr.py`) mirrors your existing constants: speech starts when frame RMS crosses an adaptive threshold (your `HeadroomGain` already tracks noise/speech RMS), utterance ends after 0.6–0.8 s of trailing silence, ends early at 0.4 s when `has_complete_ref_hint_ml()` matches (the Malayalam analogue of your adaptive endpoint), and force-splits at 8 s using your existing `_split_at_lowest_energy`. Zero new dependencies, behaviour consistent with the English path.

**Optional upgrade: Silero VAD.**
sherpa-onnx ships `VoiceActivityDetector` with `silero_vad.onnx` (~2 MB). It segments more robustly in reverberant halls and during congregational singing. Worth adding in Phase 2 if RMS endpointing proves flaky on real PA audio; not needed to prove the concept. If adopted, add it as a third `MODELS` entry with its own SHA-256 pin.

## Latency budget (ML mode, target: final < 2.5 s after speech end, p95)

| Stage | Budget | Basis |
|---|---|---|
| Trailing-silence endpoint wait | 0.6 s (0.4 s adaptive) | endpointer settings |
| Queue wait | 0–0.3 s | `refine_q` maxsize 2, priority scheduling |
| IndicConformer decode (8 s utterance) | ~0.5 s | RTF 0.057 measured, 2 threads |
| Node parse + card render | < 0.05 s | existing `parseMs` telemetry |
| **Total** | **≈ 1.1–1.5 s typical** | inside your existing 1.5 s English claim |

Phase 2's Whisper-ml refiner, when enabled, runs only on priority utterances and is skipped whenever the estimated total would exceed the deadline — the same `skipped`/`skippedLowPriority` mechanics you already have. It must never delay a final that IndicConformer already produced; if it finishes late, treat its output as a correction only if the reference changes.

## What deliberately does not change

- JSONL protocol and schemas (`schemas/python-to-node.schema.json`): no new required fields. `model` label strings like `"Offline Malayalam (IndicConformer-ml int8 CPU)"` flow through existing status handling.
- Privacy posture: audio still never leaves the laptop in `en`, `ml`, and `bilingual` modes. `PRIVACY.md` needs no change for Phases 1–2.
- Installer: one more model in the same SHA-256-verified download/USB flow; first-run download grows by ~138 MB only for users who enable Malayalam (gate the download on language selection, or download on first ML-mode start with a clear progress message).
- Zero background footprint: same standby/start/stop lifecycle; the ML recognizer loads in the same Python worker process.
