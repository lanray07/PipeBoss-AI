# Localization Workflow

## Global release candidates — 4 December 2026

The source exporter now contains 968 strings, including optional read-aloud controls. Validated machine-translation drafts for French, Spanish, German, Italian, Brazilian Portuguese, Dutch, Polish, Arabic, Hindi, Japanese, Korean, Simplified Chinese, Traditional Chinese, Turkish, Indonesian and Swedish are retained in `AppStoreAssets/LocalizationCandidates/2026-12-04`. The existing Spanish pilot plus its draft covers all 968 source strings. Other draft languages each contain 968 entries. Translation generation run: 47309382200; Free account capacity check: 47309173558. No paid translation endpoint was enabled.

These are candidates, not published language support. The 15,241 generated entries preserve named tokens, protected brands and URLs, and source hashes; 8,072 entries require the existing safety review. Review flags remain false. Do not turn all flags on merely to pass a gate. The shipping catalog is unchanged apart from new English narration copy. `validate --release` now requires every priority interface language, including languages completely absent from the catalog.

`review_catalog.py --drafts AppStoreAssets/LocalizationCandidates/2026-12-04 --output DerivedData/GlobalRelease/Review/Localizable.xcstrings` creates a separate catalog with `needs_review` states for unsigned Debug layout checks. It refuses to overwrite the shipping catalog or accept incomplete/stale candidates. The localized capture workflow uses this catalog in an ephemeral checkout; it has no signing, archive, App Store upload or publication steps. The Debug-only `--capture-language` argument selects the real UI locale. Production builds ignore capture arguments.

Narration is an optional, user-started system-voice feature for briefs, feedback and unlocked learning cards. It does not request microphone access. Stop, page disappearance, app inactivity, language changes and the Settings toggle stop speech. Missing matching voices leave the text available and explain the limitation. Foundation policy checks and simulator lifecycle tests do not prove audible output on a physical device; that check remains required.

Localized captures cold-launch the unsigned Debug review application for every screen. Warm URL delivery left the preceding view visible during CI, so it is not used for capture. Each image requires fresh proof of its screen, locale and unique launch nonce, and non-English captures reject an English fallback skills title. This check does not certify every translation or replace visual review.

## Remaining store locales — 4 December 2026

The translation target registry now maps 44 non-English UI languages to all 50 store locales. Six additional complete review candidates (Czech, European Portuguese, Russian, Thai, Ukrainian and Vietnamese) came from run 47406328116; each has 968 strings. Obvious ownership and compression-ring terminology was corrected without changing review flags. Finnish (300 strings) and Danish (75 strings) are preserved separately in `AppStoreAssets/LocalizationCandidates/Partial-2026-12-04`; they must not be passed to the complete review catalog builder.

The same run stopped with DeepL HTTP 456. A single Finnish resume also returned 456 without making progress (47407527450). The account-level usage endpoint still reported 220,978 remaining characters out of 1,000,000, so account-level arithmetic does not establish that this key can translate. An account/key restriction must be resolved or reset before more generation; no account limit, subscription or paid endpoint was changed. Kannada and Odia were absent from the account's supported target list. New runs are serialized and stop after a failed locale. Committed corrections override older workflow caches, and partial candidates are reused on resume.

The regional English CPP refresh (47408583929) verified 18 unique iPhone/iPad images across 108 placements on three named draft pages and four English locales, preserving US/UK spelling. All target versions remained `PREPARE_FOR_SUBMISSION`; default-listing assets, Duo placements and submission state were not changed. Translated UI still requires language and trade review before release. The user explicitly requested optimized localized CPP drafts: technically verified non-Duo images can be staged in these unsubmitted drafts for review without promoting translation flags or claiming shipping language support.

The local package now has 28 store locales, 560 RGB compositions and 84 page-intent variants, verified against 252 native captures. All six new languages were captured on iPhone and iPad. Their app source tree is identical across capture runs; catalog corrections have separate per-image provenance. Run 47408048362 lost an iPad runner, so only its two passed phone jobs are used. Successful runs 47410174310 and 47408879778 supply the missing tablet frames and the final Thai/Vietnamese corrections. No failed job is counted as passed. The gallery checks loaded the six new locales successfully, and 52 automated tests passed.

Localized draft refresh 47414077704 succeeded: 285 processed localized images were reused across 648 verified placements on 72 translated page/localization combinations. Together with English, all three CPP drafts now have optimized non-Duo images in 28 locales (756 placements). Image IDs, dimensions, exact page order and promotional text were read back from Apple. All versions remain `PREPARE_FOR_SUBMISSION`; no app, page or asset was submitted for review. The review flags and shipping catalog remain unchanged. Durable proof is in `AppStoreAssets/CustomProductPages/native-localized-upload-2026-12-04.json`.

Both hosted Mac inventories passed in run 47406259152. macOS 15 had Xcode through 26.3 and macOS 26 through 26.6; neither inventory contained an iPhone Duo simulator. Duo compositions are not native Duo evidence. No qualified translation reviewer or physical Duo is currently available.

`tools/create_optimized_screenshots.ps1 -OnlyLocale fr-FR -LocalizedCaptureRoot PATH_TO_CAPTURE_ROOT` composes keyworded review artwork around the matching native French captures. The same mode supports the priority locales and checks every source image's proof JSON. Its output defaults to `DerivedData/GlobalRelease/OptimizedReview`; unsupported locales fail instead of reusing English UI. These review compositions are not uploaded automatically, and Duo layouts still reuse native iPhone/iPad captures rather than asserting native Duo compatibility.

## Current Scope

- English source: `PipeBossAI/Content/AppContent.swift` and the real Swift data models.
- Native offline catalogue: `PipeBossAI/Content/Localizable.xcstrings`.
- Language selection: Onboarding and Settings > Language, persisted independently of game progress.
- Spanish pilot: partial UI, tool descriptions and first-job translations. Run the coverage validator for current totals; new content falls back to English. It is not a complete Spanish release.
- No translation API, API key, player name or saved progress is sent from the iOS app.
- iOS 17 remains supported. No language-model download is required at runtime.

The Spanish starter is hand-authored. Have a native speaker and qualified plumbing educator check terminology, safety, answer equivalence and layouts before publishing it as supported language content. Language translation does not adapt plumbing regulations to another country.

## Export Content

From the repository root, on Windows or macOS:

```powershell
swiftc PipeBossAI/Core/Models.swift PipeBossAI/Content/AppContent.swift tools/localization/main.swift -o tools/localization/export-content.exe
./tools/localization/export-content.exe tools/localization/source.json
python tools/localization/localize.py sync
```

On macOS, use `python3`; the exporter can be named `/tmp/export-content` without `.exe`.

The exporter reflects actual models, not source-code regular expressions. It excludes IDs, correct-answer references, SF Symbols, URLs and example prices. Context comments identify where each phrase is used. Changing an English phrase creates a new catalogue key and removes the old one on sync; previous translations are not silently applied to changed content.

## Auto-Translate

Use a DeepL API Free credential named `DEEPL_AUTH_KEY` in **GitHub repository Actions secrets**. Only Free keys ending in `:fx` are accepted; paid keys are rejected before any network request. Never put a credential in the app, repository or a chat message. The existing Apple signing/API secrets cannot generate translations. No local credential setup is needed. Exhausted free quota stops translation instead of switching to a paid endpoint.

```powershell
python tools/localization/localize.py translate es --dry-run
python tools/localization/localize.py translate es
python tools/localization/localize.py translate fr
python tools/localization/localize.py translate de
python tools/localization/localize.py translate pt-BR
```

Optionally pass `--glossary-id YOUR_DEEPL_GLOSSARY_ID` for a matching English/target-language trade terminology glossary. Drafts contain source hashes and explicit review flags. Named placeholders, PipeBoss branding and legal URLs are protected and checked after translation. Each completed batch is cached; interrupted runs can resume. Timeouts and retries are bounded.

The `Generate translation drafts` GitHub workflow defaults to an estimate-only dry run when dispatched manually. Main-branch content updates always produce estimates without contacting DeepL. Actual Free API requests require an explicit dispatch with `dry_run: false` and the Free secret. If the secret is missing, it generates estimates and an explicit notice only. Source and draft JSON are printed after `PIPEBOSS_TRANSLATION_FILE` markers in the job log instead of uploading retained artifacts. A small Actions cache reuses drafts on later runs. The workflow never ships unreviewed content, submits an app, or changes prices. Only public source copy is sent to the provider.

Before the new workflow is merged to main, the existing `iOS CI` workflow can call it on the feature branch. Its default `translation_locale: none` runs the iOS build; selecting a locale runs translation drafts instead. For example:

```powershell
gh workflow run ios-ci.yml --ref feature/localization-and-learning-growth -f translation_locale=all -f translation_dry_run=true
```

Inspect the estimates first. Set `translation_dry_run=false` for an actual provider request using only the GitHub secret. This route passes the translation secret explicitly, not all repository secrets.

## Review And Publish

1. Review `tools/localization/drafts/<locale>.json`. Correct translations as necessary.
2. Set `reviewed` to `true` only for individually checked entries.
3. Have a qualified educator check safety warnings, questions, repair choices, learning tips and mentor hints. Set `safetyReviewed` only after that review. Preserve wrong answers as wrong answers, without leaking the correct choice into distractors.
4. Publish the reviewed entries and validate coverage:

```powershell
python tools/localization/localize.py validate-draft tools/localization/drafts/es.json
python tools/localization/localize.py publish tools/localization/drafts/es.json
python tools/localization/localize.py validate
python tools/localization/localize.py validate --release
```

`--release` deliberately fails for incomplete languages. The current Spanish pilot fails that completeness gate. Normal development validation permits English fallback; do not mistake that for a fully translated release.

For additional languages, add the bundled language code/native name to `LocalizationPreferences`, its allowed selection list, and the Xcode project's `knownRegions`. Only expose the language after full content and layout review. The native catalogue then produces its `.lproj` bundle at build time. Do not translate saved IDs or use translated strings in game decision comparisons.

## Store Metadata

`AppStoreAssets/Metadata/localizations.json` contains draft English, Spanish, French, German and Brazilian Portuguese listing copy, plus web page title/meta description suggestions. English is ready for editorial review; the other locales are marked `releaseReady: false` until language support is complete. Nothing is uploaded automatically.

The `Prepare or apply reviewed App Store localizations` workflow uses the existing `APP_STORE_CONNECT_API_KEY_ID`, `APP_STORE_CONNECT_API_ISSUER_ID`, and `APP_STORE_CONNECT_API_KEY_BASE64` Actions secrets. The default run creates a metadata plan without contacting Apple. Applying requires explicit editable version/app-info resource IDs and `apply: true`. It accepts only PipeBoss AI resources in editable states, skips unreviewed languages, and has no pricing, purchase, submission, or release API operations. It does not create a new version automatically.

```powershell
python tools/localization/validate_metadata.py
python -m unittest discover -s tools/localization -p 'test_*.py'
```

The validator checks 30-character names/subtitles, 170-character promotional text, 4,000-character descriptions, the stricter 100-UTF-8-byte keyword limit and required legal links. These are relevant keyword hypotheses, not claims of measured search volume or ranking guarantees. App Store metadata, StoreKit product display names/descriptions and translated screenshots must be localized separately in App Store Connect.

## Device Verification

- Run the macOS iOS CI build; Windows cannot compile SwiftUI/StoreKit.
- Test language switching with existing progress, purchased packs and a running job on another tab. No career reset should occur.
- Test fresh Spanish-device onboarding, long labels, Dynamic Type, VoiceOver and narrow iPhone/iPad layouts.
- Complete every translated diagnosis/repair path and compare the same IDs/rewards with English.
- In TestFlight sandbox, test both subscriptions, each pack, cancellation, restore, expiry and refunds. StoreKit prices follow the storefront, not the app-language picker.
- Test offline reopening, English fallback, store-load failure/retry and daily energy refresh after returning to the app.
- Before release, remove the Spanish beta label only once full coverage and professional content review pass.
