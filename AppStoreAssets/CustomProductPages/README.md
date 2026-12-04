# Localized custom product pages

## Native localized screenshot refresh — 4 December 2026

Generated and verified: 440 RGB screenshot compositions from 204 final native captures, covering 17 app languages and 22 App Store locales, with 66 local page-intent review variants. All image dimensions/hashes and all 170-character promotional-text limits passed; 45 local automated tests passed. The offline gallery is saved locally at `AppStoreAssets/Screenshots/NativeLocalizedReview-2026-12-04/index.html`. The remaining 28 store locales do not yet have native translated UI capture sets. See `native-refresh-verification-2026-12-04.json` for the exact coverage, source job verification and limitations.

French copy was refreshed on all three existing Apple draft pages, with 45 screenshot placements read back and verified without errors. No new native review image was uploaded and no app or custom page was submitted.

Live inventory reconfirmed three editable pages with 50 localizations each. This check does not certify that the older screenshots satisfy the native localized UI requirement below.

The replacement workflow uses the application's real SwiftUI screens with a complete review-only translation catalog. It captures English and 16 priority languages on iPhone and iPad. A fresh process is launched for every locale/screen; the prior warm URL navigation left the first fixture active in CI. Capture proof must match the requested language, screen and unique nonce before a PNG is accepted. Jobs are split by language batch and device family.

`tools/create_optimized_screenshots.ps1` composes four keyword-informed messages around those native captures, with a localized educational-simulation footer. `tools/prepare_localized_product_pages.py` validates dimensions, checksums, native proof and complete display sequences, then selects three images in a different intent-specific order for each page. It fails on an English source substituted for another language. This produces a local review plan and cannot write to Apple.

```powershell
python tools/prepare_localized_product_pages.py --assets DerivedData/GlobalRelease/OptimizedReview --output DerivedData/GlobalRelease/OptimizedReview/custom-product-pages-plan.json
python -m unittest discover -s tools -p test_localized_product_pages.py
```

The reusable collection and assembly tools preserve per-image hashes, capture nonces, source commits and run IDs. Collection requires the matching requested language/screen filters for a partial correction run. `--require-complete` requires exact requested coverage and a successful workflow. An explicit `--job-indices` selection instead verifies those individual jobs against GitHub's successful job conclusions and their exact language/device/screen coverage; the overall workflow status is preserved, including unrelated runner queue failures. Assembly verifies every input and replaces only matching captures in the complete base:

```powershell
python tools/collect_localized_captures.py --run BASE_RUN --output DerivedData/BaseCaptures --cache DerivedData/BaseArtifacts --require-complete
python tools/collect_localized_captures.py --run CORRECTION_RUN --screens dashboard diagnosis tools --output DerivedData/CorrectedCaptures --cache DerivedData/CorrectionArtifacts --require-complete
python tools/assemble_capture_review.py --sources DerivedData/BaseCaptures DerivedData/CorrectedCaptures --output DerivedData/AssembledCaptures
./tools/prepare_native_store_assets.ps1 -LocalizedCaptureRoot DerivedData/AssembledCaptures -ReviewOutputRoot DerivedData/StoreReview
```

The final command creates store-sized compositions, per-locale manifests, three page-intent sequences per prepared locale, and a portable offline `index.html` gallery. Localized captions use script-appropriate installed fonts for Hindi, Japanese, Korean and both Chinese scripts. Screenshot review has already identified and corrected ambiguous ownership labels, compression-fitting terminology and a clipped Polish dashboard value in the candidate translations; those corrections do not substitute for full native-language or safety review.

The screenshot fixture displays Pro entitlements, including unlimited energy. Native review compositions therefore include a localized footer explicitly stating that Pro is shown and a subscription is required, alongside the educational-simulation disclosure. This follows Apple's [accurate metadata guidance, section 2.3.2](https://developer.apple.com/app-store/review/guidelines/); no particular price is embedded in the images.

The current capture matrix uses indices 0/1/2 for the three iPhone language batches and 3/4/5 for the corresponding iPad batches. Explicit job selection permits reusing five passed batches when one unrelated batch never receives a hosted runner; the missing batch can be captured on the alternative standard Mac image with the same Xcode/iOS Simulator version. No failed or unexecuted capture job is treated as successful. Renderer dependencies are Windows PowerShell with System.Drawing, the installed fonts named in the script, Python 3 and an authenticated GitHub CLI for collection.

The native translation candidates have not shipped and still require language and plumbing-safety review. Their screenshot sets therefore remain review assets. Existing Apple draft screenshots continue to disclose their English interface. Do not upload the translated UI candidates until the corresponding app interface is actually included in the release. Store locales without a complete native language candidate remain explicitly pending; translated marketing captions alone do not count as completion. Duo compositions reuse iPhone/iPad native captures and do not establish native Duo device testing.

Verified on 8 October 2026: all three pages have 50 localizations, 15 screenshot placements per localization (2,250 total), and no verification errors. All remain drafts. See `report.json` for the complete verification record.

- [Apprentice Plumbing Training in App Store Connect](https://appstoreconnect.apple.com/apps/6767889535/distribution/productpages/ea555748-77dc-4c6d-8e10-d0286807795e)
- [Plumbing Fault Diagnosis in App Store Connect](https://appstoreconnect.apple.com/apps/6767889535/distribution/productpages/f2035a62-ecd6-4883-a506-19dc5ca3558b)
- [Plumbing Tools and Heating in App Store Connect](https://appstoreconnect.apple.com/apps/6767889535/distribution/productpages/2ff33b9e-419f-4319-8332-cd039663065b)

Three draft pages use existing, complete native app captures with localized marketing captions. No new app UI or features are fabricated. Screenshots disclose that the pictured interface is English and the app is an educational simulation.

| Page | Lead screenshot | Narrative order | Approved English search keywords |
| --- | --- | --- | --- |
| Apprentice Plumbing Training | Plumbing training | Training → diagnosis → repair feedback | apprentice, trade, training, quiz |
| Plumbing Fault Diagnosis | Fault diagnosis | Diagnosis → repair feedback → tools | plumbing, plumber, drain, DIY |
| Plumbing Tools and Heating | Plumbing tools | Tools → diagnosis → repair feedback | tools, pipe, heating, boiler |

Each page targets all 50 App Store locales already present in the editable 1.0.2 listing. Each localization has three screenshots for 6.5-inch iPhone, 6.7-inch iPhone and 12.9-inch iPad, plus six iPhone Duo screenshots covering its inner and outer displays. A text-free header is reused where available on the source listing. The source images remain unchanged in Apple's Asset Library; only new placements and their display order are created.

Promotional text reuses the existing machine-translated caption set in `tools/duo-captions.json`; English variants use theme-specific copy. It fits Apple's 170-character limit and includes the educational/English-interface disclosure. Translations have not had native-speaker review. Optimization here means matching the first screenshot, copy and eligible search terms to a specific intent; no measured conversion or search-volume improvement is claimed.

Apple permits assigning only keywords from the latest approved listing for the corresponding localization. The workflow selects a distinct set for each page where eligible. Localizations without matching approved keywords retain localized creative and promotional text; their pending keyword eligibility is recorded rather than inventing or silently inserting English keywords. Approving localized default-listing keywords is a separate release task.

## Workflow and scope

`tools/custom_product_pages.mjs` uses the repository's existing App Store Connect API secrets in GitHub Actions. It never exports credentials. With `CPP_APPLY=true`, it creates or resumes the named draft pages, checks source screenshot coverage, creates reusable asset placements, orders them, and reads back the placement IDs to verify exact source image identity and ordering. Only extra placements on these named editable drafts are removed; library images and default product-page placements are preserved.

Without `CPP_APPLY=true`, it inventories pages only. `CPP_LOCALES` optionally limits a pilot run. The workflow cannot submit to App Review, release the app, or change pricing. Pages remain in Prepare for Submission; their generated URLs are not a claim that Apple has approved them.

Push-triggered runs only inspect existing pages. Manual runs default to inspection; the explicit `apply` input enables draft changes, and `locales` can limit them to selected locale codes. The successful full creation run was GitHub Actions run 37764862477.

`report.json` records live page IDs, URLs, localized copy, assigned keywords, screenshots and verification. The App Store app is 6767889535, and the source version resource is fe8bb46d-7337-47c4-8fb1-d224ddce21f1.

Apple references:

- https://developer.apple.com/help/app-store-connect/create-custom-product-pages/configure-multiple-product-page-versions
- https://developer.apple.com/documentation/appstoreconnectapi/placing-assets-on-your-app-store-surfaces
