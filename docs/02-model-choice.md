# 02 — Model Choice: Why IndicConformer-ml int8, and What Was Rejected

## Recommendation

**Primary engine: AI4Bharat IndicConformer Malayalam, int8 ONNX, via sherpa-onnx.**
Packaging: `akm9191/sherpa-onnx-indicconformer-ml-int8` on Hugging Face.

- Model: AI4Bharat IndicConformer Malayalam hybrid CTC/RNNT (`ai4bharat/indicconformer_stt_ml_hybrid_ctc_rnnt_large`), CTC branch, MIT licence.
- Packaging lineage: ONNX conversion from `jeswinjestin/sherpa-onnx-nemo-ctc-indicconformer-malayalam` (CC-BY-4.0), with the CTC head sliced to the 256 Malayalam tokens + blank, `subsampling_factor` metadata corrected 8 → 4, and dynamic int8 quantization (482 MB → 138 MB).
- Runtime: `sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model="model.int8.onnx", tokens="tokens.txt", num_threads=2)` — the exact runtime version already pinned in `service/requirements.txt` (`sherpa-onnx==2.0.3`). No new pip dependencies.
- Files:
  - `model.int8.onnx` — 137,677,591 bytes — SHA-256 `390b8f9e7092324d9da586829114db62f792e917d59e86e57771f058ff0d6733`
  - `tokens.txt` — 2,823 bytes — SHA-256 `6b025c3055708763a952d21b73556ed02c9abd88cc706ff42e3cb94a984bdb88`
- Download (Hugging Face resolve URLs):
  - https://huggingface.co/akm9191/sherpa-onnx-indicconformer-ml-int8/resolve/main/model.int8.onnx
  - https://huggingface.co/akm9191/sherpa-onnx-indicconformer-ml-int8/resolve/main/tokens.txt
  - Model card: https://huggingface.co/akm9191/sherpa-onnx-indicconformer-ml-int8

## Alignment with the attempts already parked

This recommendation was checked against the routes already tried and parked in this project, and it agrees with those verdicts:

- **Whisper (faster-whisper / small / medium) on CPU: parked, correctly.** Too slow for the ~1.5 s live-latency budget on a quad-core church laptop, and prone to hallucinations on Malayalam speech, which caused false Bible triggers before the englishness guard. Nothing in this pack resurrects Whisper as a live engine. The fine-tuned `whisper-small-malayalam-v2` appears only as an optional Phase 2 refiner that the existing deadline scheduler may skip, and its output is never trusted without the same false-trigger evaluation as everything else (`03-evaluation-plan.md`).
- **PyTorch / HuggingFace transformers (`ml_asr_server.py`, removed): parked, correctly.** A ~2+ GB PyTorch runtime, slow startup, and installer bloat are incompatible with the lightweight CPU-only sherpa-onnx design. This pack adds **no PyTorch and no new pip dependencies**: IndicConformer is NeMo-based, but the recommended packaging is a pre-exported ONNX model loaded by `sherpa_onnx.OfflineRecognizer.from_nemo_ctc`, i.e. the runtime already pinned in `service/requirements.txt`. Installer impact is the 138 MB int8 model only, downloaded and SHA-256-verified the same way as the existing models.
- **IndicConformer → ONNX / sherpa-onnx: this is the project's own #1 Malayalam v2 candidate**, and this pack is a concrete implementation of it rather than a competing proposal. Terminology mapping: in the v2 architecture it is the opt-in Malayalam model (described there as a Pass-2 slot). In `ml` mode it produces the finals directly, because the English streaming Pass 1 cannot emit Malayalam script; in `bilingual` mode it runs as the parallel Malayalam pass on the same utterances, which is the Pass-2-style slot. Either way the JSONL protocol, parser, and ContextEngine are unchanged.
- **The englishness guard stays, but must become language-aware.** The guard exists because hallucinated transcripts created false triggers; that protection is still wanted for English-engine output. It must not, however, suppress Malayalam-script finals from the ML engine, whose `lowEnglishness` is expected and correct. The routing rule is script-first: Malayalam script (U+0D00–U+0D7F) overrides the englishness flag; the guard continues to apply to Latin-script finals exactly as today. See `lib/streamAsrManager_ml_patch.md` section 8.

### Measured performance (model card, Oct 2026)

60 clips (936 s) from the FLEURS `ml_in` test split, punctuation stripped, numbers not normalised:

| Build | Size | WER | CER | Speed (x86, 2 threads) |
|---|---|---|---|---|
| fp32 source (metadata fixed) | 482 MB | 25.3% | 6.1% | RTF 0.037 |
| **int8 (recommended)** | **138 MB** | **26.7%** | **5.8%** | **RTF 0.057** |

Notes on reading these numbers:
- Malayalam is agglutinative; WER overstates the damage. **CER 5.8%** is the better guide to how much text survives intact.
- The model writes numbers as words while FLEURS references use digits, which inflates WER. For Voice Assist this is a feature: your parser consumes Malayalam number words natively.
- FLEURS is clean, close-mic read speech. A reverberant church hall through a PA will be worse. Treat 26.7% WER as a floor, not a promise — the evaluation plan (`03-evaluation-plan.md`) measures the real thing.
- Reference detection does not need perfect transcripts. It needs book names and number words to survive. CER ~6% suggests most characters — including most book-name characters — do survive; the confusions table absorbs the systematic exceptions.

## Comparison

| Option | Malayalam accuracy | CPU speed | Size | Licence | Verdict |
|---|---|---|---|---|---|
| **IndicConformer-ml int8 (sherpa-onnx)** | 26.7% WER / 5.8% CER (FLEURS) | RTF 0.057 (2 threads) | 138 MB | MIT weights, CC-BY-4.0 packaging | **Primary engine.** Same runtime, offline, fast enough for pseudo-streaming partials |
| `sajilck/whisper-small-malayalam-v2` CT2 int8 | 32.7% WER / 4.2% CER (leakage-free test, 231 clips); FP32 31.2% / 4.0% | ~1.9× faster than FP32 Transformers but still around/slower than realtime on 2 cores; Malayalam tokenizes into many tokens so decoding dominates | ~250 MB (`ct2-int8/`) | Apache-2.0 | **Phase 2 refiner only.** Better CER, but too slow to be the primary real-time engine on a quad-core church laptop |
| IndicConformer + Whisper-ml-v2 ensemble, 5-gram LM pick | 29.1% WER / 3.45% CER (same leakage-free set) | Sum of both | ~390 MB | MIT + Apache-2.0 | Phase 2 ceiling if accuracy needs it; complexity not justified for MVP |
| Stock Whisper (any size, zero-shot) | >100% WER reported for Malayalam (Large v3 on clean read speech); fine-tuned small: 18–31% vs 214% zero-shot small in published comparisons | — | — | MIT | **Rejected.** Never ship stock Whisper for Malayalam |
| Sarvam Saaras realtime (cloud) | Vendor-tuned for Indian languages incl. code-mixing; no public sermon-domain WER | <1 s partials over WebSocket | 0 (cloud) | Commercial API | **Phase 3 opt-in only.** Breaks the 100%-offline promise; needs API key, internet, `PRIVACY.md` change. Server-side can set auth header: `wss://api.sarvam.ai/speech-to-text-realtime/ws`, `model=saaras:v4`, `language_code=ml-IN`, `mode=codemix`, 16 kHz linear16, `keyterms` biased with Malayalam book names |
| Google Chirp 3 / AssemblyAI / Soniox / Gladia (cloud) | All list `ml-IN` realtime | Streaming | 0 (cloud) | Commercial | Same objection as Sarvam; Chirp additionally reported to transliterate English↔Malayalam inconsistently under code-mixing |

## Code-mixing behaviour (the honest weak spot)

Malayalam preaching in the UK mixes English constantly: "Matthew chapter one verse three", "turn to Romans eight twenty-eight", English theological terms mid-sentence.

- The IndicConformer CTC head in this packaging is **Malayalam-only** (256 tokens). English words cannot be output in Latin script; they emerge transliterated into Malayalam script or garbled. For references this is often fine — മത്തായി, റോമർ, യോഹന്നാൻ are exactly what your Malayalam aliases match, and English number words frequently emerge as Malayalam number words, which your number parser handles.
- The failure mode is English book names with no close Malayalam transliteration in the alias list, or heavy English sentences. Mitigations, in order:
  1. **Bilingual mode** (decode with both engines, merge, dedupe) — the English engine hears the English spans natively.
  2. **Transliterated-English confusions/keywords**: seed entries for ചാപ്റ്റർ (chapter), വേഴ്സ് (verse), വൺ/ടു/ത്രീ (one/two/three) — included in this pack's confusions additions and Manglish module notes, marked provisional until observed in real transcripts.
  3. **Phase 2 Whisper-ml refiner** on priority utterances, which handles code-mixing more gracefully.
- What to measure: in evaluation, label code-mixed references separately. If bilingual mode recall on code-mixed refs is <80% while pure-Malayalam recall is ≥90%, Phase 2 moves from optional to necessary.

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| FLEURS ≠ sermon domain (PA echo, far-field, singing, overlapping amens) | Recall drops, false triggers rise | Desk-feed input (your app already supports line-in/loopback), HeadroomGain AGC already handles hot PA levels; evaluate on real recordings; keep Auto-Present opt-in until thresholds pass |
| Older fp32 packaging has wrong `subsampling_factor` (drops half of every utterance, WER ~65%) | Catastrophic silent failure | Pin the int8 repo + SHA-256 in the downloader; never substitute model files without re-verifying hashes |
| Hugging Face availability / link rot | First-run download fails | Same pattern as your k2-fsa downloads: SHA-256 verify + offline USB/`--models-dir` copy path; consider mirroring the two files in your own release assets (licences permit redistribution with attribution) |
| Model writes numbers as words, parser expects digits sometimes | Missed refs if number words unhandled | Already handled: your Malayalam number parser covers 1–176 in script; this pack extends Manglish to 176. Add fixtures for word-form numbers (included) |
| Chillu/orthography variants in CTC output | Alias misses | Your `normalizeMalayalamChillu` already normalizes; add observed variants to confusions from real logs |
| CPU contention in bilingual mode on minimum-spec laptops | Latency creep | ML decode is ~6% of realtime; deadline scheduler already sheds low-priority work; keep laptop on AC power (existing guidance) |
| Licence attribution missed in redistribution | Compliance issue | Exact `NOTICE` lines in `04-licence-and-attribution.md`; retain AI4Bharat MIT + packaging CC-BY-4.0 credits |

## What "good enough" means for this app

Voice Assist does not need broadcast-quality Malayalam transcripts. It needs: book name recognized, chapter number recognized, verse number recognized, and no phantom references from casual speech. A 6% CER engine with a tolerant slot-filling parser, a confusions table mined from real mishearings, and context carry-over (book mentioned once, then "അഞ്ചാം വാക്യം" verse-only follow-ups) is a realistic path to the ≥90% explicit-reference recall target. The evaluation plan is how we find out if reality agrees.
