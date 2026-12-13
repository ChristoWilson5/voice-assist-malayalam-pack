# Patch Guide: `lib/streamAsrManager.js` — Language State

Goal: teach the Node manager about `en | ml | bilingual` with minimal, surgical changes. `processText()`, `ContextEngine`, speculative-preview logic, and VerseVIEW sending need **no changes** — they already handle Malayalam text.

## 1. Constants (near `MODEL_DIR`)

```js
const MODEL_DIR_ML = path.join(LOCAL_DATA_DIR, 'models', 'sherpa-onnx-indicconformer-ml-int8');
const ML_MODEL_FILE = path.join(MODEL_DIR_ML, 'model.int8.onnx');
const ML_TOKENS_FILE = path.join(MODEL_DIR_ML, 'tokens.txt');
```

## 2. Constructor state

```js
this.language = 'en'; // 'en' | 'ml' | 'bilingual'
```

## 3. Installation checks

Keep `isInstalled()` as the English check (existing callers depend on it). Add:

```js
isMlInstalled() {
  return fs.existsSync(PYTHON_EXE) && fs.existsSync(ML_MODEL_FILE)
      && fs.existsSync(ML_TOKENS_FILE) && fs.existsSync(SCRIPT_PATH);
}

isLanguageInstalled(language = this.language) {
  if (language === 'ml') return this.isMlInstalled();
  if (language === 'bilingual') return this.isInstalled() && this.isMlInstalled();
  return this.isInstalled();
}
```

## 4. Language setter (mirrors `setFollowReading` / `setSmartDedupe`)

```js
setLanguage(language) {
  const next = ['en', 'ml', 'bilingual'].includes(language) ? language : 'en';
  if (next === this.language) return;
  this.language = next;
  // Recognizers are built at spawn time: restart the worker if it exists.
  if (this.child) {
    const wasRunning = this.running;
    this.shutdown();
    this.prewarm();
    if (wasRunning) this.start({ device: this.activeDevice || 'default', sourceType: this.sourceType });
  }
  this.emit('event', { type: 'status', ...this.getStatus() });
}
```

If you prefer to avoid a worker restart mid-service, gate the UI control to "applies next Start" and drop the restart branch — but a restart is ~1–2 s and only happens on an explicit operator action. Either is fine; pick one and note it in the UI tooltip.

## 5. `prewarm()` spawn args per language

Current args: `--model-dir <zipformer-en> --parakeet-dir <…> --refiner <mode> --standby`. Change to build args by language:

```js
const args = [SCRIPT_PATH, '--language', this.language, '--standby'];
if (this.language !== 'ml') {
  args.push('--model-dir', MODEL_DIR,
            '--parakeet-dir', path.join(LOCAL_DATA_DIR, 'models', 'sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8'),
            '--refiner', refinerMode);
}
if (this.language !== 'en') {
  args.push('--ml-model-dir', MODEL_DIR_ML, '--ml-threads', '2');
}
```

Guard the top of `prewarm()`: if `!this.isLanguageInstalled()` then set `modelName` to a clear message (e.g. `'Malayalam model not downloaded'`) and emit status instead of spawning — the UI turns this into the download prompt (see `ui/language-selector_patch.md`). English-only installs with `language: 'en'` never hit this path.

## 6. `start()` pass-through

```js
start({ device = 'default', sourceType = null, language = null } = {}) {
  if (language) this.language = language; // validated by setLanguage callers / server route
  if (!this.isLanguageInstalled()) {
    throw new Error(this.language === 'en'
      ? 'Offline streaming ASR (sherpa-onnx Zipformer) is not installed in %LOCALAPPDATA%\\VoiceAssistForVerseVIEW.'
      : 'Malayalam model is not installed. Download it from Settings → Language, or run: node scripts/download-malayalam-model.js');
  }
  // …existing body unchanged…
}
```

## 7. `getStatus()` additions

```js
language: this.language,
mlInstalled: this.isMlInstalled(),
```

Existing fields (`installed`, `running`, `model`, `pass1Only`, …) keep their meanings. Note `pass1Only` derives from the model label regex; ML labels contain neither "zipformer" alone nor parakeet/whisper, so ML finals are correctly treated as full finals.

## 8. `handlePythonMessage()` — bilingual routing (the only behavioural change)

Today, `final` handling computes `estimateEnglishness` and `lowEnglishness`, then calls `processText`. **Make the englishness guard language-aware before anything else in this section.** The guard was added because Whisper hallucinations on Malayalam speech caused false Bible triggers, and it should keep doing that job for English-engine output. But a Malayalam-script final from the ML engine will always score low Englishness, correctly. If the guard suppresses or down-weights low-Englishness finals anywhere in the chain (final handling, candidate scoring, or Auto-Present eligibility), Malayalam will silently never trigger. The rule:

- If the final's text contains Malayalam script (`/[\u0D00-\u0D7F]/`) and the active language is `ml` or `bilingual`, the englishness guard does not apply. Script presence is the routing signal; `lowEnglishness` is expected and informational.
- Latin-script finals keep today's guard behaviour unchanged, in every mode. That is where hallucination protection belongs.
- Log guard bypasses (`englishness_guard_bypassed_ml_script`) alongside the existing guard logs, so session logs show exactly why a Malayalam final was allowed through. The evaluation plan (`docs/03-evaluation-plan.md`) counts false triggers per hour from these logs, and the guard's protection is measured, not assumed.

In `ml` mode that is the only change: finals are Malayalam, and with the script-first rule above they flow to `processText` exactly like English finals do today.

In `bilingual` mode both engines emit finals for the same utterance. Route before `processText`:

```js
} else if (msg.type === 'final') {
  if (this.running) {
    const text = String(msg.text || '');
    const hasMlScript = /[\u0D00-\u0D7F]/.test(text);
    if (this.language === 'bilingual') {
      // ML engine output (Malayalam script) is authoritative for Malayalam
      // speech; English output is authoritative otherwise. Suppress the
      // English transcript when a Malayalam-script final for the same
      // utterance window has just been processed, and vice versa.
      const nowT = Number(msg.tAudio) || 0;
      if (hasMlScript) this._lastMlFinalT = nowT;
      const mlJustFired = this._lastMlFinalT != null && Math.abs(nowT - this._lastMlFinalT) <= 2.0;
      if (!hasMlScript && mlJustFired) {
        this._logEvent({ type: 'final_suppressed_bilingual', text, tAudio: nowT });
        return { ok: true };
      }
    }
    // …existing final handling unchanged…
  }
}
```

Add `this._lastMlFinalT = null;` in the constructor and clear it in `resetContext()`. Even without suppression, ContextEngine smart-dedupe collapses identical references — suppression mainly prevents the English engine's garbled transliterations of Malayalam speech from creating spurious candidates. Keep the log event so bilingual routing is auditable in session logs.

Partials need no routing change: ML partials carry `stable` exactly like English ones, and speculative preview already requires `stable` + `isSpeculationAllowed()`.

## 9. `server.js` / UI events (minimal)

Wherever existing settings events (`setFollowReading`, `setSmartDedupe`, …) are routed from the UI socket to the manager, add one parallel route:

```js
case 'setLanguage':
  streamAsrManager.setLanguage(msg.language);
  break;
```

And one for the model download button:

```js
case 'downloadMalayalamModel': {
  const { ensureMalayalamModel } = require('./scripts/download-malayalam-model');
  ensureMalayalamModel()
    .then(() => streamAsrManager.emit('event', { type: 'status', ...streamAsrManager.getStatus() }))
    .catch((err) => streamAsrManager.emit('event', { type: 'status', ...streamAsrManager.getStatus(), error: err.message }));
  break;
}
```

(Adjust to your actual routing shape; the point is one new event each, following the existing pattern. Long downloads should report progress — `curl --progress-bar` output can be streamed to a status field if you want polish; a simple "Downloading Malayalam model…" status plus completion event is enough for MVP.)

## 10. Regression checklist

- `language: 'en'` (default): spawn args, status, and behaviour identical to v1.0.0-rc.2; existing test suite passes untouched.
- Switch en → ml with model present: worker restarts, `ready` label shows IndicConformer-ml, Malayalam WAV replay produces cards.
- Switch to ml without model: clear status error, no crash, English still selectable.
- Bilingual: one card per reference on mixed audio; session log shows suppressions.
- `getStatus()` consumers (UI top bar) tolerate the two new fields (they will; extra fields are ignored by your schema validator's UI side — confirm `node-to-ui.schema.json` allows additional properties on `status`, or add `language`/`mlInstalled` to that schema).
