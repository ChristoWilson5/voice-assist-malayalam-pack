# Malayalam Transcription for Voice Assist for VerseVIEW — Implementation Pack

Hi Joel,

**TL;DR: your parser already speaks Malayalam. Your ASR doesn't. This pack adds the missing ASR half.**

Your RefParse v2 (`lib/refparse/malayalam.js`) already has a 66-book Malayalam/Manglish alias lexicon, Malayalam number parsing for 1–176 (cardinals, ordinals, possessives, joined compounds), chillu normalization, and Malayalam chapter/verse/range keywords. But both ASR passes are English-only (streaming Zipformer-en, then Parakeet-TDT / Whisper `.en`), so Malayalam speech never becomes Malayalam text for that parser to consume.

The fix that fits your architecture and your 100%-offline promise:

- Add **AI4Bharat IndicConformer Malayalam, int8 ONNX** (`akm9191/sherpa-onnx-indicconformer-ml-int8`, 138 MB) as a second ASR engine, loaded through the same `sherpa_onnx` Python runtime you already ship.
- It emits the **same JSONL `final` events** (`{type, text, tAudio, …}`) into the same Node pipeline. **No parser changes are required for the MVP**, and no new pip dependencies.
- Measured on FLEURS Malayalam test clips: **WER 26.7%, CER 5.8%, RTF 0.057** on 2 x86 threads — i.e. an 8-second utterance decodes in roughly half a second on a church laptop. (FLEURS is clean read speech; sermon numbers will differ. See `docs/03-evaluation-plan.md`.)
- One real parser gap is covered too: your Manglish number map only covers 1–10. `lib/malayalam_manglish_numbers.js` extends it systematically to 176.

Everything in this pack is written against your actual files and function names (`build_recognizer`, `refine_utterance`, `run_live_mic`, `run_wav_concurrent_replay`, `StreamAsrManager.prewarm()`, your `MODELS` array in `scripts/download-models.js`, your fixtures format). New code is clearly marked; nothing here asks you to restructure the app.

**And good news: this lands where you already landed.** Your parked attempts are the reason this pack looks the way it does. Whisper on CPU was too slow and hallucinated false triggers on Malayalam speech, so Whisper appears here only as an optional, deadline-skipped Phase 2 refiner, never as the live engine. The PyTorch `ml_asr_server.py` route bloated the installer, so this pack adds no PyTorch and no new pip dependencies at all: IndicConformer runs as ONNX inside the sherpa-onnx runtime you already ship, and the only download is the 138 MB model. IndicConformer to ONNX/sherpa-onnx is your own #1 candidate for the Malayalam v2 architecture, so treat this pack as a concrete implementation of that candidate: in your terminology it slots in as the opt-in Malayalam model; in Malayalam-only mode it produces the finals directly (the English Pass 1 cannot emit Malayalam text), and in Bilingual mode it runs as the parallel Malayalam pass alongside the English pipeline. One thing to watch, covered in `lib/streamAsrManager_ml_patch.md` section 8: the englishness guard you added against Whisper hallucinations must become language-aware, so it never suppresses Malayalam-script finals.

## The 30–60 minute MVP path

1. **Download the model** (2 min): run `scripts/download-malayalam-model.js` from this pack, or merge its `MODELS` entry into your `scripts/download-models.js`. It SHA-256-verifies `model.int8.onnx` + `tokens.txt` into `%LOCALAPPDATA%\VoiceAssistForVerseVIEW\models\sherpa-onnx-indicconformer-ml-int8\`, with the same offline USB/`--models-dir` behaviour as your existing installer.
2. **Smoke-test the model alone** (2 min): `python service/malayalam_asr.py path\to\malayalam.wav` prints a transcript and decode RTF. If this works, the model/runtime side is proven before you touch `stream_asr.py`.
3. **Wire the Python side** (20–30 min): follow `service/stream_asr_ml_patch.md` — new `--language en|ml|bilingual` and `--ml-model-dir` args, ML recognizer construction, finals through your existing `refine_q` worker and `emit()` unchanged.
4. **Wire the Node side** (10–15 min): follow `lib/streamAsrManager_ml_patch.md` — language state, per-language spawn args in `prewarm()`, status field. `processText()` and the ContextEngine need no changes.
5. **Add the UI toggle** (10 min): `ui/language-selector_patch.md` — English / Malayalam / Bilingual segmented control plus a model-not-installed state.
6. **Run the tests**: merge `test/malayalam_fixtures.json` into your corpus and run your existing test command; run `node --test test/malayalam_numbers.test.js` for the Manglish extension.
7. **Test on a real sermon before trusting it live**: `docs/03-evaluation-plan.md` uses your own `run_wav_concurrent_replay` harness. Target: ≥90% recall on explicit references, <1 false trigger/hour, p95 final latency <2.5 s after speech end.

## What's in this pack

| Pack file | Goes to (your repo) | Phase | Effort |
|---|---|---|---|
| `service/malayalam_asr.py` | `service/malayalam_asr.py` (new file) | 1 | drop-in |
| `service/stream_asr_ml_patch.md` | edits in `service/stream_asr.py` | 1 | ~30 min |
| `lib/streamAsrManager_ml_patch.md` | edits in `lib/streamAsrManager.js` (+ tiny `server.js` note) | 1 | ~15 min |
| `scripts/download-malayalam-model.js` | merge into `scripts/download-models.js` or ship alongside | 1 | ~10 min |
| `ui/language-selector_patch.md` | edits in `public/index.html`, `public/app.js` | 1 | ~15 min |
| `lib/malayalam_manglish_numbers.js` | merge into `lib/refparse/malayalam.js` | 1 | ~10 min |
| `lib/confusions_ml_additions.json` | merge into `lib/refparse/confusions.json` (seed entries, verify first) | 1–2 | review |
| `test/malayalam_fixtures.json` | merge into `test/corpus/fixtures.json` | 1 | drop-in |
| `test/malayalam_numbers.test.js` | `test/malayalam_numbers.test.js` (new) | 1 | drop-in |
| `docs/01-architecture-fit.md` | design rationale, bilingual mode, latency budget | — | read |
| `docs/02-model-choice.md` | why IndicConformer, alternatives, licences, risks | — | read |
| `docs/03-evaluation-plan.md` | real-sermon test protocol and acceptance thresholds | — | read |
| `docs/04-licence-and-attribution.md` | exact `NOTICE` lines and SHA-256 table | 1 | ~5 min |
| `pack-manifest.json` | machine-readable file map | — | — |

## Phases

- **Phase 1 — Offline Malayalam MVP (this pack):** IndicConformer ML finals + pseudo-streaming partials, language selector, Manglish numbers to 176, Malayalam fixtures. Keeps the 100%-offline, CPU-only promise intact.
- **Phase 2 — Accuracy refiner (optional):** `sajilck/whisper-small-malayalam-v2` CTranslate2 int8 as a deadline-skipped Pass-2 for priority utterances only, mirroring your existing Parakeet/Whisper refiner slot. It is slower (around realtime on 2 cores), so it must never block finals. An IndicConformer+Whisper ensemble with a Malayalam LM pick measured 29.1% WER / 3.45% CER vs 32.7% / 4.2% for Whisper int8 alone on the same leakage-free test set. Details in `docs/02-model-choice.md`.
- **Phase 3 — Cloud opt-in (optional, breaks offline):** Sarvam Saaras realtime (`ml-IN`, codemix) for churches that explicitly accept cloud transcription. Default **off**, separate privacy wording, `PRIVACY.md` update required. Server-side (Node/Python) can set the `api-subscription-key` header, so true WebSocket streaming is possible. Not needed for Malayalam support; listed only so the trade-off is documented.

## Honest caveats (please read before merging)

- **All accuracy numbers here are from clean read speech (FLEURS), not sermons.** Malayalam preaching through a PA, with code-mixing and congregational noise, will be worse. The evaluation plan exists precisely to measure your real conditions. Do not ship Malayalam as "supported" until it passes on a real desk-feed recording.
- **The CTC head is sliced to 256 Malayalam tokens.** English words spoken inside Malayalam speech get transliterated into Malayalam script or garbled. For Bible references this mostly helps ("Matthew" → മത്തായി, which your parser already knows), and the model writes numbers as words, which your number parser already handles. But English-heavy code-mixing is the weakest case — Bilingual mode (decode the same utterance with both engines, merge, let the parser dedupe) is the mitigation, described in `docs/01-architecture-fit.md`.
- **Seed confusions are unverified.** `lib/confusions_ml_additions.json` entries are plausible IndicConformer mishearings marked `provisional: true, sessions: ["ml-seed"]`. Promote only the ones you observe in real transcripts, exactly like your existing confusion-mining loop.
- **Use this exact model packaging.** The int8 repo fixes `subsampling_factor` metadata (8 → 4); the older fp32 packaging without that fix drops the second half of utterances (WER ~65%). Hashes are pinned in the downloader.
- **Never use stock Whisper for Malayalam.** Zero-shot Whisper Malayalam WER is over 100% in published measurements — effectively unusable. Only the fine-tuned `whisper-small-malayalam-v2` is a sane Whisper option, and only as a refiner.

## Why this matters

Agape Tabernacle (Reading) runs a Malayalam service every Sunday, 11:00–13:00, and there are many Malayalam Pentecostal churches in the UK in the same position: VerseVIEW already displays Malayalam Bible text, your app already parses Malayalam references, and the only missing link is hearing Malayalam speech. This pack closes that link without compromising the offline design that makes your app trustworthy in a church hall with no internet.

Thank you for building Voice Assist and open-sourcing it. Happy to test builds on real sermon audio and feed back mishearing logs for the confusions table.

— Christo (via this pack)
