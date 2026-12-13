# Patch Guide: UI Language Selector (`public/index.html`, `public/app.js`)

Goal: one segmented control, one download state, zero layout surgery. The control sits with the existing audio-source picker in the top bar, because language + audio source together define a listening session.

## HTML (next to the audio source `<select>`)

```html
<div class="lang-selector" role="group" aria-label="Listening language">
  <button type="button" data-lang="en" class="lang-btn is-active">English</button>
  <button type="button" data-lang="ml" class="lang-btn">മലയാളം</button>
  <button type="button" data-lang="bilingual" class="lang-btn">Bilingual</button>
</div>
<div id="ml-model-banner" class="model-banner" hidden>
  <span>Malayalam model (138 MB, one-time download) is not installed yet.</span>
  <button type="button" id="ml-download-btn">Download Malayalam model</button>
  <span id="ml-download-status" aria-live="polite"></span>
</div>
```

Labels: use "മലയാളം" for the Malayalam button — operators scanning for it think in Malayalam. Keep button text short; put explanations in `title` tooltips:
- English: "English sermon (existing engine)"
- മലയാളം: "Malayalam sermon (offline IndicConformer)"
- Bilingual: "Mixed English + Malayalam service (runs both engines)"

## CSS (append to `public/style.css`, reuse existing top-bar button styles)

```css
.lang-selector { display: inline-flex; gap: 4px; }
.lang-btn { /* match existing top-bar button padding/radius */ }
.lang-btn.is-active { /* match existing active/primary state */ }
.model-banner { /* match existing warning/status banner styles */ }
```

Match your existing classes rather than introducing a new visual language; the snippets above are structural only.

## JS (`public/app.js`)

State comes from the existing `status` event (`getStatus()` now includes `language` and `mlInstalled`). Render from status; never keep a divergent local copy.

```js
// Send: operator picks a language
document.querySelectorAll('.lang-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    send({ type: 'setLanguage', language: btn.dataset.lang });
  });
});

// Download button
document.getElementById('ml-download-btn')?.addEventListener('click', () => {
  document.getElementById('ml-download-status').textContent = 'Downloading… (138 MB, one-time)';
  send({ type: 'downloadMalayalamModel' });
});

// Receive: reflect status
function renderLanguageStatus(status) {
  document.querySelectorAll('.lang-btn').forEach((btn) => {
    btn.classList.toggle('is-active', btn.dataset.lang === status.language);
  });
  const needsMl = status.language !== 'en';
  document.getElementById('ml-model-banner').hidden = !(needsMl && !status.mlInstalled);
  // Start Listening stays disabled while the selected language's model is missing
  startBtn.disabled = needsMl && !status.mlInstalled;
}
```

Wire `renderLanguageStatus` into your existing `status` event handler. Event names (`setLanguage`, `downloadMalayalamModel`) match `lib/streamAsrManager_ml_patch.md` §9.

## Behaviour details

- **Persist the choice** wherever you already persist operator settings (same mechanism as audio source / Auto-Present). A Malayalam church should not re-select language every Sunday. Default for existing installs: `en` (no surprise changes on upgrade).
- **Model-missing state:** selecting മലയാളം or Bilingual without the model shows the banner and disables Start. The download button triggers `ensureMalayalamModel()` server-side; on completion the next `status` event hides the banner and enables Start. On failure, surface the error text (SHA-256 mismatch, network) in `#ml-download-status` — never fail silently.
- **Offline note:** when Malayalam is active, the existing privacy/offline indicator stays truthful — ML mode is fully offline. Suggested tooltip or settings footnote: "Malayalam listening runs entirely on this laptop (IndicConformer, 138 MB model). No audio leaves the computer." No `PRIVACY.md` change needed for Phases 1–2.
- **Transcript pane:** Malayalam finals render right-to-left? No — Malayalam is left-to-right; no bidi handling needed. Do ensure the transcript font stack includes a Malayalam-capable fallback (e.g. `'Noto Sans Malayalam', 'Malayalam Sangam MN', sans-serif` appended to the existing stack) so script never renders as boxes on minimal Windows installs. Verse cards already display Malayalam Bible text from VerseVIEW, so card fonts are proven; the transcript pane is the only new surface.
- **Keyboard:** optional shortcut `L` cycles language when not typing in an input. Only add it if it does not collide with existing shortcuts (`Ctrl+1/2/3` card projection etc. are unaffected).
- **Help (`?` button / user guide):** add three lines: what each language mode does, that Malayalam needs a one-time 138 MB download, and "use the sound-desk feed, keep the laptop on AC power" (already your guidance — repeat it for Malayalam, where echo hurts more).

## Acceptance checks

1. Fresh install: English active, no banner, Start enabled (existing behaviour preserved).
2. Click മലയാളം without model: banner appears, Start disabled, download works, banner clears, Start enables.
3. Listening in Malayalam: transcript pane shows Malayalam script (not boxes), status bar shows the IndicConformer model label.
4. Reload page: language choice persists.
5. Switch back to English mid-session: worker restarts cleanly, listening resumes, no duplicate cards.
