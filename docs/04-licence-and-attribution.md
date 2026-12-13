# 04 — Licence and Attribution

Malayalam support adds one model download and (optionally, Phase 2) a second. Both are redistributable with attribution. Nothing here changes your Apache-2.0 code licence; these lines belong in `NOTICE` and the README "Author, Data & Licences" section, alongside your existing sherpa-onnx/Parakeet credits.

## Phase 1 model: IndicConformer Malayalam int8

| Item | Detail |
|---|---|
| Weights | AI4Bharat IndicConformer Malayalam (`ai4bharat/indicconformer_stt_ml_hybrid_ctc_rnnt_large`), **MIT licence** |
| ONNX packaging | `jeswinjestin/sherpa-onnx-nemo-ctc-indicconformer-malayalam` (commit `df51f97ec88b14b37a0beede6b547b4e534b50f8`), **CC-BY-4.0**; credits `sulabhkatiyar/indicconformer-120m-onnx` / `trysem/indicconformer-120m-onnx` for ONNX weights |
| int8 build used here | `akm9191/sherpa-onnx-indicconformer-ml-int8` (vocabulary sliced to Malayalam, `subsampling_factor` corrected, dynamic int8 quantization) |
| Runtime | sherpa-onnx (k2-fsa), Apache-2.0 — already credited in your `NOTICE` |
| Model card | https://huggingface.co/akm9191/sherpa-onnx-indicconformer-ml-int8 |

### SHA-256 pins (verify before every release)

| File | Bytes | SHA-256 |
|---|---|---|
| `model.int8.onnx` | 137,677,591 | `390b8f9e7092324d9da586829114db62f792e917d59e86e57771f058ff0d6733` |
| `tokens.txt` | 2,823 | `6b025c3055708763a952d21b73556ed02c9abd88cc706ff42e3cb94a984bdb88` |

Download URLs:
- https://huggingface.co/akm9191/sherpa-onnx-indicconformer-ml-int8/resolve/main/model.int8.onnx
- https://huggingface.co/akm9191/sherpa-onnx-indicconformer-ml-int8/resolve/main/tokens.txt

If you mirror these files in your own GitHub release assets (permitted), keep the hashes identical and update only the URL in the `MODELS` entry. Do not re-quantize or re-export without re-running the evaluation plan — quantization changes transcripts, and transcripts are what the confusions table is tuned against.

### Exact NOTICE lines to add

```
Malayalam speech model (downloaded on first use, SHA-256 verified):
  - AI4Bharat IndicConformer Malayalam (ai4bharat/indicconformer_stt_ml_hybrid_ctc_rnnt_large), MIT License.
  - ONNX / sherpa-onnx packaging: jeswinjestin/sherpa-onnx-nemo-ctc-indicconformer-malayalam, CC-BY-4.0,
    crediting sulabhkatiyar/indicconformer-120m-onnx and trysem/indicconformer-120m-onnx.
  - int8 build: akm9191/sherpa-onnx-indicconformer-ml-int8 (Malayalam vocabulary slice,
    subsampling_factor correction, dynamic int8 quantization).
```

CC-BY-4.0 requires attribution and an indication of changes. The lines above satisfy attribution; "changes" are the vocabulary slice, metadata correction, and quantization, all documented on the model card — link the model card from the README licences section and the obligation is met.

## Phase 2 model (only if adopted): Whisper-small Malayalam v2

| Item | Detail |
|---|---|
| Model | `sajilck/whisper-small-malayalam-v2`, fine-tuned from OpenAI Whisper-small (MIT), model released **Apache-2.0** |
| Build to use | Pre-converted `ct2-int8/` folder (~250 MB) for faster-whisper/CTranslate2, matching your existing optional Whisper refiner path |
| Model card | https://huggingface.co/sajilck/whisper-small-malayalam-v2 |
| NOTICE line | `Malayalam refinement model (optional): sajilck/whisper-small-malayalam-v2, Apache License 2.0, fine-tuned from OpenAI Whisper (MIT).` |

Pin SHA-256 hashes for the CT2 files at adoption time (compute on first download, then hard-code, exactly like your existing models). Do not ship Phase 2 without pins.

## Phase 3 (only if adopted): Sarvam cloud

Sarvam Saaras is a commercial API. Adopting it means: a Sarvam account/API key held by the church, audio leaving the laptop during services, and a `PRIVACY.md` rewrite for that mode. It is **not** covered by the offline licences above and must never be enabled by default. This pack recommends against it unless a church explicitly asks for cloud accuracy over offline privacy.

## Code in this pack

The new code in this pack (`service/malayalam_asr.py`, `lib/malayalam_manglish_numbers.js`, `scripts/download-malayalam-model.js`, tests, fixtures) is offered for inclusion in Voice Assist for VerseVIEW under the project's Apache-2.0 licence. Seed confusions and fixtures contain no Bible text beyond book names and references, so no Bible-database licensing is implicated; verse text continues to come from the user's local VerseVIEW installation at runtime, as today.
