# Malayalam transcription pack for Voice Assist for VerseVIEW

An offline Malayalam speech-recognition integration pack for
[Voice Assist for VerseVIEW](https://github.com/joel-devbox/voice-assist-for-verseview)
by Joel James — the free, 100% offline Windows companion app that listens to
sermons, detects spoken Bible references, and projects verses into VerseVIEW.

## The short version

Voice Assist's reference parser already handles Malayalam at the text level
(66-book Malayalam/Manglish aliases and Malayalam number words 1–176 in
`lib/refparse/malayalam.js`). Both speech-recognition passes are English-only,
so Malayalam speech never reaches that parser.

This pack adds the missing ears: **AI4Bharat IndicConformer Malayalam (int8
ONNX, 138 MB)** running in the same sherpa-onnx runtime the app already ships,
emitting the same JSONL transcript events into the existing parser. No new app,
no protocol change, no new pip dependencies, and the 100% offline promise stays
intact.

Measured on FLEURS Malayalam test speech: WER 26.7%, CER 5.8%, RTF 0.057.
Sermon performance must be proven on a real desk-feed recording first — see
`docs/03-evaluation-plan.md`.

## Start here

- [`README-FOR-JOEL.md`](README-FOR-JOEL.md) — main guide: MVP path, file map, caveats
- [`docs/01-architecture-fit.md`](docs/01-architecture-fit.md) — gap analysis, language modes, latency budget
- [`docs/02-model-choice.md`](docs/02-model-choice.md) — why IndicConformer, and what was rejected
- [`docs/03-evaluation-plan.md`](docs/03-evaluation-plan.md) — real-sermon test protocol and acceptance thresholds
- [`docs/04-licence-and-attribution.md`](docs/04-licence-and-attribution.md) — licences, NOTICE lines, SHA-256 pins

## What's inside

| Path | Purpose |
| --- | --- |
| `service/malayalam_asr.py` | Drop-in Malayalam recognizer, pseudo-streaming partials, RMS endpointer, WAV smoke test |
| `service/stream_asr_ml_patch.md` | Wiring guide for `service/stream_asr.py` |
| `lib/streamAsrManager_ml_patch.md` | Language state and spawn-args guide for `lib/streamAsrManager.js` |
| `lib/malayalam_manglish_numbers.js` | Manglish numbers extended from 1–10 to 176 |
| `lib/confusions_ml_additions.json` | Seed Malayalam ASR confusions (provisional — verify against real logs) |
| `scripts/download-malayalam-model.js` | SHA-256-verified model downloader with offline USB copy |
| `test/malayalam_fixtures.json` | 30 Malayalam parser fixtures in the app's corpus format |
| `test/malayalam_numbers.test.js` | Node tests for the Manglish number extension |
| `ui/language-selector_patch.md` | English / Malayalam / Bilingual selector guide |

## Model

- `akm9191/sherpa-onnx-indicconformer-ml-int8` (Hugging Face)
- Weights: AI4Bharat IndicConformer Malayalam, MIT licence
- ONNX packaging lineage: CC-BY-4.0 (see `docs/04-licence-and-attribution.md`)
- `model.int8.onnx` SHA-256: `390b8f9e7092324d9da586829114db62f792e917d59e86e57771f058ff0d6733`

## Status

Phase 1 (this pack): offline IndicConformer Malayalam MVP.
Phase 2 (optional): fine-tuned Whisper-small Malayalam as a deadline-skipped refiner.
Phase 3 (optional, cloud opt-in only): Sarvam Saaras `ml-IN` — breaks the offline
promise, so it stays off by default and out of scope here.

Prepared for Agape Tabernacle Church's Sunday Malayalam service, Reading.
Real desk-feed sermon recordings are available for evaluation testing.
