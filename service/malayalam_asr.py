"""
Malayalam offline ASR for Voice Assist for VerseVIEW.

Drop-in companion to service/stream_asr.py. Adds an AI4Bharat IndicConformer
Malayalam recognizer (int8 ONNX, sherpa-onnx OfflineRecognizer.from_nemo_ctc)
that plugs into the existing utterance-buffer / refine-queue / JSONL-final
pipeline without changing the Python->Node protocol.

Design notes:
  - No new pip dependencies: sherpa_onnx + numpy only (already pinned).
  - The recognizer is non-streaming (offline CTC). Pseudo-streaming partials
    are produced by re-decoding the growing utterance buffer about once per
    second; at the measured RTF (~0.057, 2 threads) this is cheap.
  - Endpointing mirrors stream_asr.py constants: 200 ms frames, 2 s pre-roll,
    8 s utterance cap, 0.6-0.8 s trailing silence, 0.4 s adaptive endpoint
    when a complete Malayalam reference hint is present.
  - Malayalam priority / complete-ref regexes mirror _PRIORITY_REF_RE and
    _COMPLETE_REF_HINT_RE in stream_asr.py so ML reference utterances get the
    same priority scheduling and adaptive endpointing as English ones.

Smoke test (model alone, no Node needed):
    python service/malayalam_asr.py path\\to\\malayalam.wav
    python service/malayalam_asr.py path\\to\\malayalam.wav --model-dir <dir>

Model: akm9191/sherpa-onnx-indicconformer-ml-int8
  model.int8.onnx  sha256 390b8f9e7092324d9da586829114db62f792e917d59e86e57771f058ff0d6733
  tokens.txt       sha256 6b025c3055708763a952d21b73556ed02c9abd88cc706ff42e3cb94a984bdb88
Weights: AI4Bharat IndicConformer Malayalam (MIT). Packaging CC-BY-4.0.
"""
import argparse
import os
import re
import sys
import time
import wave

import numpy as np

SAMPLE_RATE = 16000
BLOCK_SAMPLES = 3200  # 200 ms frames, matches stream_asr.py
FRAME_SEC = BLOCK_SAMPLES / SAMPLE_RATE

MODEL_FILENAME = "model.int8.onnx"
TOKENS_FILENAME = "tokens.txt"
MODEL_LABEL = "Offline Malayalam (IndicConformer-ml int8 CPU)"
MODEL_LABEL_BILINGUAL = "Two-Pass Offline Bilingual (Zipformer-en + IndicConformer-ml CPU)"

# ---------------------------------------------------------------------------
# Malayalam reference regexes (mirror the English ones in stream_asr.py)
# ---------------------------------------------------------------------------

# Malayalam book stems (script). Stems, not full alias lists: the parser in
# lib/refparse/malayalam.js owns the authoritative alias lexicon; these stems
# only drive priority scheduling and adaptive endpointing, so recall matters
# more than precision here.
_ML_BOOK_STEMS = (
    "ഉല്പത്തി|ഉൽപ്പത്തി|പുറപ്പാട്|ലേവ്യ|സംഖ്യ|ആവർത്തന|യോശുവ|ന്യായാധിപ|രൂത്ത്|രൂത്|"
    "ശമൂവേൽ|രാജാക്കന്മാർ|ദിനവൃത്താന്തം|എസ്രാ|നെഹെമ്യാവ്|നെഹമ്യാവ്|എസ്ഥേർ|എസ്തേർ|"
    "ഇയ്യോബ്|അയ്യോബ്|സങ്കീർത്തന|സംഗീർത്തന|സദൃശവാക്യ|സദൃശ്യവാക്യ|സഭാപ്രസംഗി|"
    "ഉത്തമഗീതം|യെശയ്യാവ്|യശയ്യാവ്|യിരെമ്യാവ്|വിലാപ|യെഹെസ്കേൽ|യഹെസ്കേൽ|"
    "ദാനീയേൽ|ദാനിയേൽ|ഹോശേയ|യോവേൽ|ആമോസ്|ഓബദ്യാവ്|യോനാ|യോന|മീഖാ|മീഖ|"
    "നഹൂം|ഹബക്കൂക്ക്|ഹബക്കൂക്|സെഫന്യാവ്|ഹഗ്ഗായി|സെഖര്യാവ്|മലാഖി|മത്തായി|മതായി|"
    "മർക്കോസ്|മർക്കൊസ്|ലൂക്കോസ്|ലൂക്കൊസ്|യോഹന്നാൻ|യോഹനാൻ|പ്രവൃത്തികൾ|പ്രവർത്തികൾ|"
    "റോമർ|രോമർ|കൊരിന്ത്യർ|ഗലാത്യർ|എഫെസ്യർ|എഫേസ്യർ|ഫിലിപ്പിയർ|കൊലൊസ്സ്യർ|കൊലോസ്യർ|"
    "തെസ്സലൊനീക്യർ|തിമൊഥെയൊസ്|തിമോത്തിയോസ്|തീത്തൊസ്|തീത്തോസ്|ഫിലേമോൻ|"
    "എബ്രായർ|ഹെബ്രായർ|യാക്കോബ്|പത്രോസ്|പത്രൊസ്|യൂദാ|യൂദ|വെളിപ്പാട്|വെളിപാട്|"
    # Manglish stems (bilingual / transliterated transcripts)
    "mathai|matthai|markos|markose|lukos|lukose|yohannan|romar|sankeerthanam|"
    "sankeerthanangal|ulpathi|purappadu|yoshuva|yiremyavu|yeshayyavu|daniyel|"
    "korinthiyar|galathiyar|ephesiyar|philippiyar|kolossyar|thessalonikyar|"
    "thimotheyos|theethos|ebrayar|yakkob|pathros|velipadu|velippadu|pravarthikal|"
    "shamuvel|rajakkanmar|dinavrithantham|nehemyavu|iyyob|sadrishavakyangal|"
    "sabhaprasangi|uthamageetham|vilapangal|yeheskel|hosheya|yovel|obadyavu|"
    "yona|meekha|nahoom|sephanyavu|sekharyavu|malakhi|yuda|yooda"
)

# Malayalam + Manglish number words (cardinal stems; ordinals share stems).
_ML_NUMBER_WORDS = (
    "ഒന്ന്|ഒന്നു|ഒന്നാം|രണ്ട്|രണ്ടു|രണ്ടാം|മൂന്ന്|മൂന്നു|മൂന്നാം|നാല്|നാലു|നാലാം|"
    "അഞ്ച്|അഞ്ചു|അഞ്ചാം|ആറ്|ആറു|ആറാം|ഏഴ്|ഏഴു|ഏഴാം|എട്ട്|എട്ടു|എട്ടാം|"
    "ഒമ്പത്|ഒൻപത്|പത്ത്|പത്തു|പത്താം|പതിനൊന്ന്|പന്ത്രണ്ട്|പതിമൂന്ന്|പതിനാല്|"
    "പതിനഞ്ച്|പതിനാറ്|പതിനേഴ്|പതിനെട്ട്|പത്തൊമ്പത്|പത്തൊൻപത്|"
    "ഇരുപത്|ഇരുപത്തി|ഇരുപത്ത|മുപ്പത്|മുപ്പത്തി|മുപ്പത്ത|നാൽപ്പത്|നാൽപത്|"
    "നാൽപ്പത്തി|അമ്പത്|അൻപത്|അമ്പത്തി|അറുപത്|അറുപത്തി|എഴുപത്|എഴുപത്തി|"
    "എൺപത്|എൺപത്തി|തൊണ്ണൂറ്|തൊണ്ണൂറ്റി|നൂറ്|നൂറു|നൂറ്റി|നൂറ്റ|"
    "onnu|onn|randu|rand|moonnu|moon|naalu|nalu|anchu|anju|aaru|ezhu|ettu|"
    "onpathu|ompathu|pathu|pathinonn|panthrandu|pathimoonn|pathinaalu|"
    "pathinanchu|pathinaaru|pathinezhu|pathinettu|pathonpathu|"
    "irupathu|irupathi|muppathu|muppathi|nalpathu|nalpathi|anpathu|anpathi|"
    "arupathu|arupathi|ezhupathu|ezhupathi|enpathu|enpathi|thonnooru|"
    "nooru|nootti|muthal|vare"
)

_ML_CHAPTER_VERSE_WORDS = (
    "അധ്യായം|അദ്ധ്യായം|അധ്യായത്തിൽ|അദ്ധ്യായത്തിൽ|അധ്യായത്തിലെ|വാക്യം|വാക്യങ്ങൾ|"
    "വാക്യത്തിൽ|വാക്യത്തിലെ|മുതൽ|വരെ|adhyayam|adhyaayam|vakyam|vaakyam|"
    "vakyangal|chapter|verse|verses|ചാപ്റ്റർ|വേഴ്സ്"
)

# Priority: any Malayalam book stem, chapter/verse cue, number word, or digit
# (ASCII or Malayalam digits ൦-൯) means "run the refiner / decode first".
ML_PRIORITY_RE = re.compile(
    r"(?:%s|%s|%s|[0-9]|[൦-൯])" % (_ML_BOOK_STEMS, _ML_CHAPTER_VERSE_WORDS, _ML_NUMBER_WORDS),
    re.IGNORECASE,
)

# Complete-ref hint: book stem, then within ~40 chars a chapter/verse cue or
# two number-ish tokens. Used for the adaptive 0.4 s endpoint, mirroring
# _COMPLETE_REF_HINT_RE in stream_asr.py.
_ML_NUM_TOKEN = r"(?:[0-9]{1,3}|[൦-൯]{1,3}|%s)" % _ML_NUMBER_WORDS
ML_COMPLETE_REF_HINT_RE = re.compile(
    r"(?:%s).{0,40}?(?:(?:%s)\s*%s|%s\s*[:\-]\s*%s|%s\s+%s)" % (
        _ML_BOOK_STEMS,
        _ML_CHAPTER_VERSE_WORDS, _ML_NUM_TOKEN,
        _ML_NUM_TOKEN, _ML_NUM_TOKEN,
        _ML_NUM_TOKEN, _ML_NUM_TOKEN,
    ),
    re.IGNORECASE,
)

# Pre-numbered Psalm pattern: "24-ാം സങ്കീർത്തനം" (number before book name).
ML_PRE_PSALM_RE = re.compile(
    r"%s\s*(?:[-–—]?\s*(?:ാം|ആം|aam))?\s+(?:സങ്കീർത്തനം|സങ്കീർത്തനങ്ങൾ|sankeerthanam)" % _ML_NUM_TOKEN,
    re.IGNORECASE,
)

ML_SCRIPT_RE = re.compile(r"[\u0D00-\u0D7F]")


def has_malayalam_script(text):
    """True if text contains Malayalam script (U+0D00-U+0D7F)."""
    return bool(text and ML_SCRIPT_RE.search(text))


def is_priority_utterance_ml(text):
    """Malayalam analogue of _is_priority_utterance() in stream_asr.py."""
    return bool(text and ML_PRIORITY_RE.search(text))


def has_complete_ref_hint_ml(text):
    """Malayalam analogue of _has_complete_ref_hint() in stream_asr.py."""
    if not text:
        return False
    return bool(ML_COMPLETE_REF_HINT_RE.search(text) or ML_PRE_PSALM_RE.search(text))


# ---------------------------------------------------------------------------
# Recognizer construction / decoding
# ---------------------------------------------------------------------------

def build_malayalam_recognizer(model_dir, threads=2):
    """Load IndicConformer-ml int8 via sherpa-onnx NeMo CTC offline recognizer.

    Returns the recognizer. Raises FileNotFoundError with a clear message if
    the model files are missing (run scripts/download-malayalam-model.js).
    """
    try:
        import sherpa_onnx
    except Exception as e:  # pragma: no cover - environment error path
        raise RuntimeError(
            "sherpa_onnx is not available (%s). Malayalam ASR needs the same "
            "sherpa-onnx runtime as the English engine (service/requirements.txt)." % e
        ) from e

    model_path = os.path.join(model_dir, MODEL_FILENAME)
    tokens_path = os.path.join(model_dir, TOKENS_FILENAME)
    for p in (model_path, tokens_path):
        if not os.path.isfile(p):
            raise FileNotFoundError(
                "Malayalam model file missing: %s\n"
                "Run: node scripts/download-malayalam-model.js "
                "(or copy the model folder via --models-dir from USB)." % p
            )

    recognizer = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
        model=model_path,
        tokens=tokens_path,
        num_threads=max(1, int(threads)),
        sample_rate=SAMPLE_RATE,
        feature_dim=80,
        decoding_method="greedy_search",
        provider="cpu",
    )
    return recognizer


def decode_utterance(recognizer, samples):
    """Decode one utterance buffer (float32 mono 16 kHz in [-1, 1]) to text.

    Returns (text, decode_seconds). Empty/very short buffers return ("", 0.0).
    """
    if recognizer is None or samples is None or len(samples) < SAMPLE_RATE // 4:
        return "", 0.0
    audio = np.asarray(samples, dtype=np.float32)
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak < 0.0015:
        return "", 0.0
    t0 = time.perf_counter()
    stream = recognizer.create_stream()
    stream.accept_waveform(SAMPLE_RATE, audio)
    recognizer.decode_stream(stream)
    text = (stream.result.text or "").strip()
    return text, time.perf_counter() - t0


# ---------------------------------------------------------------------------
# Pseudo-streaming partials
# ---------------------------------------------------------------------------

class MalayalamPartialDecoder:
    """Re-decode the growing utterance buffer to emit streaming-style partials.

    Feed 200 ms frames with accept_frame(). Every `decode_every_frames`
    frames (default 5 = 1 s) the buffer is decoded; the caller emits a
    `partial` JSONL event when `changed` is True. `stable` becomes True when
    two consecutive decodes agree, matching the stable-partial rule the Node
    speculative preview already enforces. Call decode_final() on endpoint.
    """

    def __init__(self, recognizer, decode_every_frames=5, max_frames=40):
        self.recognizer = recognizer
        self.decode_every_frames = max(1, int(decode_every_frames))
        self.max_frames = max(5, int(max_frames))
        self.reset()

    def reset(self):
        self.frames = []
        self._since_decode = 0
        self.last_text = ""
        self._prev_text = ""
        self.stable = False

    def accept_frame(self, samples):
        """Append one frame. Returns (text, changed, stable, decode_sec)."""
        if samples is not None and len(samples):
            self.frames.append(np.asarray(samples, dtype=np.float32))
            if len(self.frames) > self.max_frames:
                self.frames = self.frames[-self.max_frames:]
        self._since_decode += 1
        if self._since_decode < self.decode_every_frames or not self.frames:
            return self.last_text, False, self.stable, 0.0
        self._since_decode = 0
        text, dt = decode_utterance(self.recognizer, np.concatenate(self.frames))
        changed = text != self.last_text
        self.stable = bool(text) and text == self._prev_text
        self._prev_text = self.last_text
        self.last_text = text
        return text, changed, self.stable, dt

    def decode_final(self):
        """Decode the full buffer at endpoint. Returns (text, decode_sec)."""
        if not self.frames:
            return "", 0.0
        return decode_utterance(self.recognizer, np.concatenate(self.frames))

    def buffer_audio(self):
        return np.concatenate(self.frames) if self.frames else None


# ---------------------------------------------------------------------------
# RMS endpointer (mirrors stream_asr.py endpoint behaviour)
# ---------------------------------------------------------------------------

class RmsEndpointer:
    """Trailing-silence endpointer for the non-streaming ML recognizer.

    Feed one 200 ms frame RMS at a time via update(). Returns one of:
      "speech"  - inside an utterance, keep buffering
      "silence" - outside an utterance
      "endpoint" - utterance just ended; decode the buffer now
    `ep_reason` records why: "normal", "adaptive_0.4s", or "cap_8s_split",
    matching the epReason strings stream_asr.py already emits.
    """

    def __init__(
        self,
        trailing_silence_sec=0.7,
        adaptive_silence_sec=0.4,
        min_speech_sec=0.4,
        max_utterance_sec=8.0,
        speech_rms_floor=0.003,
    ):
        self.trailing_frames = max(1, round(trailing_silence_sec / FRAME_SEC))
        self.adaptive_frames = max(1, round(adaptive_silence_sec / FRAME_SEC))
        self.min_speech_frames = max(1, round(min_speech_sec / FRAME_SEC))
        self.max_frames = max(5, round(max_utterance_sec / FRAME_SEC))
        self.speech_rms_floor = speech_rms_floor
        self.reset()

    def reset(self):
        self.in_speech = False
        self.speech_frames = 0
        self.silence_frames = 0
        self.utt_frames = 0
        self.ep_reason = None
        self._noise_rms = 0.002

    def _is_speech(self, rms):
        # Adaptive threshold, same shape as HeadroomGain's speech detector.
        thresh = max(self.speech_rms_floor, self._noise_rms * 2.2)
        if rms < thresh:
            self._noise_rms = 0.92 * self._noise_rms + 0.08 * max(rms, 1e-5)
            return False
        return True

    def update(self, rms, partial_text=""):
        self.ep_reason = None
        speech = self._is_speech(float(rms or 0.0))

        if not self.in_speech:
            if speech:
                self.in_speech = True
                self.speech_frames = 1
                self.silence_frames = 0
                self.utt_frames = 1
                return "speech"
            return "silence"

        self.utt_frames += 1
        if speech:
            self.speech_frames += 1
            self.silence_frames = 0
            if self.utt_frames >= self.max_frames:
                self.ep_reason = "cap_8s_split"
                self._end()
                return "endpoint"
            return "speech"

        self.silence_frames += 1
        if self.speech_frames < self.min_speech_frames:
            # Too short to be speech (click, cough): drop back to silence.
            if self.silence_frames >= self.trailing_frames:
                self.reset()
                return "silence"
            return "speech"

        if (
            self.silence_frames >= self.adaptive_frames
            and partial_text
            and has_complete_ref_hint_ml(partial_text)
        ):
            self.ep_reason = "adaptive_0.4s"
            self._end()
            return "endpoint"

        if self.silence_frames >= self.trailing_frames:
            self.ep_reason = "normal"
            self._end()
            return "endpoint"

        if self.utt_frames >= self.max_frames:
            self.ep_reason = "cap_8s_split"
            self._end()
            return "endpoint"
        return "speech"

    def _end(self):
        self.in_speech = False
        self.speech_frames = 0
        self.silence_frames = 0
        self.utt_frames = 0


# ---------------------------------------------------------------------------
# Smoke test: transcribe one WAV file with the ML model alone
# ---------------------------------------------------------------------------

def _read_wav_16k(path):
    with wave.open(path, "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sw != 2:
        raise ValueError("Expected 16-bit PCM WAV, got sample width %d bytes" % sw)
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if nch > 1:
        audio = audio.reshape(-1, nch).mean(axis=1).astype(np.float32)
    if sr != SAMPLE_RATE and len(audio):
        target = max(1, int(round(len(audio) * SAMPLE_RATE / float(sr))))
        xp = np.linspace(0.0, 1.0, len(audio), endpoint=False)
        x_new = np.linspace(0.0, 1.0, target, endpoint=False)
        audio = np.interp(x_new, xp, audio).astype(np.float32)
    return audio


def _default_model_dir():
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return os.path.join(local, "VoiceAssistForVerseVIEW", "models",
                            "sherpa-onnx-indicconformer-ml-int8")
    return os.path.join(os.path.expanduser("~"), ".local", "share",
                        "VoiceAssistForVerseVIEW", "models",
                        "sherpa-onnx-indicconformer-ml-int8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Malayalam ASR smoke test (IndicConformer-ml int8)")
    ap.add_argument("wav", help="Path to a Malayalam WAV file (16-bit PCM)")
    ap.add_argument("--model-dir", default=_default_model_dir(),
                    help="Folder containing model.int8.onnx + tokens.txt")
    ap.add_argument("--threads", type=int, default=2)
    args = ap.parse_args(argv)

    try:
        recognizer = build_malayalam_recognizer(args.model_dir, threads=args.threads)
    except (FileNotFoundError, RuntimeError) as e:
        print("[ERROR] %s" % e, file=sys.stderr)
        return 1

    audio = _read_wav_16k(args.wav)
    dur = len(audio) / float(SAMPLE_RATE)
    # Decode in <=8 s utterance-sized chunks, like the live pipeline.
    texts = []
    total_dt = 0.0
    step = SAMPLE_RATE * 8
    for i in range(0, max(1, len(audio)), step):
        text, dt = decode_utterance(recognizer, audio[i:i + step])
        total_dt += dt
        if text:
            texts.append(text)
    transcript = " ".join(texts).strip()
    print(transcript)
    rtf = (total_dt / dur) if dur > 0 else 0.0
    print("[ml-asr] audio %.1fs  decode %.2fs  RTF %.3f  priority=%s  completeRef=%s"
          % (dur, total_dt, rtf, is_priority_utterance_ml(transcript),
             has_complete_ref_hint_ml(transcript)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
