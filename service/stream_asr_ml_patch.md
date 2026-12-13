# Patch Guide: `service/stream_asr.py` — Malayalam Engine

Goal: add `--language en|ml|bilingual` without changing the JSONL protocol, the utterance machinery, or the English path. All new ML logic lives in `service/malayalam_asr.py` (drop-in, same folder); this guide only wires it in. Function names below are your actual ones.

## 1. Imports and constants (top of file, after existing imports)

```python
from malayalam_asr import (
    MalayalamPartialDecoder,
    RmsEndpointer,
    build_malayalam_recognizer,
    decode_utterance as decode_ml_utterance,
    has_complete_ref_hint_ml,
    has_malayalam_script,
    is_priority_utterance_ml,
    MODEL_LABEL as ML_MODEL_LABEL,
    MODEL_LABEL_BILINGUAL as ML_BILINGUAL_LABEL,
)
```

`malayalam_asr.py` imports only `sherpa_onnx` + `numpy` (guarded), so no `requirements.txt` change.

## 2. Priority / complete-ref regexes: union, don't replace

Your `_is_priority_utterance()` and `_has_complete_ref_hint()` drive priority scheduling and the adaptive 0.4 s endpoint. Extend both to OR the Malayalam checks:

```python
def _is_priority_utterance(text):
    return bool(text and (_PRIORITY_REF_RE.search(text) or is_priority_utterance_ml(text)))

def _has_complete_ref_hint(text):
    return bool(text and (_COMPLETE_REF_HINT_RE.search(text) or has_complete_ref_hint_ml(text)))
```

English behaviour is unchanged (the ML regexes only add matches on Malayalam/Manglish tokens).

## 3. CLI args (in `main()` / argparse setup)

Add alongside `--model-dir`, `--parakeet-dir`, `--refiner`:

```python
parser.add_argument("--language", choices=["en", "ml", "bilingual"], default="en")
parser.add_argument("--ml-model-dir", default=None,
                    help="Folder with model.int8.onnx + tokens.txt (IndicConformer-ml)")
parser.add_argument("--ml-threads", type=int, default=2)
```

Keep the default `en` so every existing launch path (bats, standby prewarm, WAV replay invocations) behaves identically.

## 4. Recognizer construction

Where `build_recognizer(model_dir, threads, hotwords_score)` is called for Pass 1, branch on language:

```python
ml_recognizer = None
if language in ("ml", "bilingual"):
    if not ml_model_dir:
        emit({"type": "error", "error": "Malayalam model not configured (--ml-model-dir missing). Run the Malayalam model download."})
        return  # match your existing fatal-error handling
    ml_recognizer = build_malayalam_recognizer(ml_model_dir, threads=ml_threads)

recognizer = None
if language in ("en", "bilingual"):
    recognizer, hw_path = build_recognizer(model_dir, threads, hotwords_score)
```

Model label strings for `ready`/`warm` events:
- `ml`: `"Offline Malayalam (IndicConformer-ml int8 CPU)"` (`ML_MODEL_LABEL`)
- `bilingual`: `"Two-Pass Offline Bilingual (Zipformer-en + IndicConformer-ml CPU)"` (`ML_BILINGUAL_LABEL`)

These flow through `StreamAsrManager` status unchanged; its `pass1Only` regex (`/zipformer/i` without parakeet/whisper) will read `false` for ML labels, which is correct — ML finals are full decodes, not Pass-1-only previews.

## 5. Refiner behaviour in ML mode

`build_refiner()` / `refine_utterance()` stay as-is for English. Two rules for ML:

1. **Never run English refiners (Parakeet / Whisper `.en`) on Malayalam-script text.** In the refiner worker, before calling `refine_utterance`, check the Pass-1/ML text: if `has_malayalam_script(raw_text)` and language is `ml`, skip Pass 2 and emit the ML decode as the final. In `bilingual`, run the English refiner only on the English engine's utterance, never on ML output.
2. **Phase 2 hook (optional, later):** a Whisper-ml refiner slots into the same worker: `refine_utterance_ml(refiner_ml, audio_np, raw_text)` using faster-whisper with the pre-converted `ct2-int8` model and `language="ml"`, `beam_size=1`, `condition_on_previous_text=False`, plus your existing no-speech/repetition guards. Gate it with the existing deadline logic (`est_total > deadline_sec` → emit unrefined final with `skipped: true`). Do not let it delay ML finals: IndicConformer output is the final unless the refiner returns in time **and** changes the parsed reference.

## 6. Live mic path (`run_live_mic`)

Your loop already: reads 200 ms frames → `HeadroomGain.process()` → Pass-1 decode → partial/endpoint handling → `refine_q` → worker emits `final`. ML mode reuses everything except the decode step:

- Maintain `ml_decoder = MalayalamPartialDecoder(ml_recognizer)` and `ml_endpointer = RmsEndpointer()` alongside the existing `pre_roll` / `utt_frames` buffering. Feed the **same** `p1_samples` (post-HeadroomGain) frames to both.
- Each frame: `state = ml_endpointer.update(rms, ml_decoder.last_text)`.
  - On `"speech"`: `text, changed, stable, dt = ml_decoder.accept_frame(p1_samples)`. If `changed`, emit a partial exactly like the English path:
    ```python
    emit({"type": "partial", "text": text, "stable": stable,
          "tAudio": round(t_audio, 3), "tWall": round(dt, 4)})
    ```
    Node only speculatively previews `stable` partials, so provisional Malayalam cards inherit your existing flip-rate auto-pause protection for free.
  - On `"endpoint"`: take `audio_np = ml_decoder.buffer_audio()` (fall back to your `np.concatenate(utt_frames)`), enqueue `(audio_np, ml_decoder.last_text, t_audio, t_sp_end, ml_endpointer.ep_reason, is_priority, t_enq)` on the existing `refine_q`. The worker decodes with `decode_ml_utterance(ml_recognizer, audio_np)` and emits the final with your existing fields (`tSpeechEnd`, `epWaitSec`, `queueWaitSec`, `decodeSec`, `rtf`, …) so latency telemetry and the schema stay valid. Then `ml_decoder.reset()`, `ml_endpointer.reset()`, and keep your last-2-frames pre-roll behaviour.
- `cap_8s_split`: `RmsEndpointer` reports it via `ep_reason`; split the buffer with your existing `_split_at_lowest_energy` and carry the tail into the next utterance, same as the English cap path.
- `level` events, keep-awake/power handling, stdin watchdog, device-change handling: untouched.

### Bilingual mode in the live loop

Run both decode paths on the same frames. On endpoint, enqueue **two** items (English utterance as today; ML utterance as above). Emission order: emit the ML final first if its text contains Malayalam script (it is the authoritative transcript for Malayalam speech), else the English final first. Node-side routing (see `lib/streamAsrManager_ml_patch.md`) prevents double-processing; ContextEngine dedupe collapses identical references. If `refine_q` is full, drop the English Pass-2 refinement before dropping an ML final — ML decode is cheap and is the only source of Malayalam text.

## 7. WAV replay (`run_wav_replay`, `run_wav_concurrent_replay`)

These are your evaluation harness — ML support here is what makes `docs/03-evaluation-plan.md` runnable.

- `run_wav_concurrent_replay`: producer thread unchanged. In the consumer loop, branch the Pass-1 decode: ML mode uses `MalayalamPartialDecoder` + `RmsEndpointer` over the same `p1_chunk` frames; endpoint enqueues to the same `refine_q`; `refiner_worker` decodes ML items with `decode_ml_utterance` and emits finals with the full latency split (`epWaitSec`, `queueWaitSec`, `decodeSec`, `rtf`) exactly as today. `summary` telemetry unchanged.
- `run_wav_replay` (simple path): decode each endpointed utterance with `decode_ml_utterance` and emit `final` with `rawText` = last partial text. Fine for quick checks; prefer the concurrent path for latency numbers.
- Priority scheduling in the worker already calls `_is_priority_utterance`, which now includes Malayalam (step 2) — ML reference utterances automatically get priority and deadline protection.

## 8. Standby / warm behaviour

In standby mode, load the ML recognizer when `--language` includes ML (it loads in ~1 s; 138 MB) and include it in the `warm` event's `model` label so the UI shows the right engine name before listening starts. If the ML model files are missing, emit `error` with the downloader instruction and keep the English engine usable — a missing optional model must never brick the app for English-only churches.

## 9. What to verify after patching

1. `--language en` WAV replay: byte-identical behaviour to before (existing fixtures pass).
2. `--language ml` on a Malayalam WAV: `ready` shows the ML label; partials appear ~1 s apart; finals contain Malayalam script; session log records matches.
3. `--language bilingual` on mixed audio: both transcripts logged; no duplicate cards for the same reference.
4. Missing ML model: clean `error` event, English mode still starts.
5. Schema validation: no `python->node` violations in dev mode (`VV_RELEASE` unset) — ML events use only existing fields.
