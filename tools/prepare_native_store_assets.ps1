param(
    [Parameter(Mandatory=$true)][string]$LocalizedCaptureRoot,
    [Parameter(Mandatory=$true)][string]$ReviewOutputRoot
)
$ErrorActionPreference = 'Stop'
$languageMap = @{
    'en-GB'='en'; 'en-US'='en'; 'en-AU'='en'; 'en-CA'='en';
    'fr-FR'='fr'; 'fr-CA'='fr'; 'es-ES'='es'; 'es-MX'='es'; 'de-DE'='de';
    'it'='it'; 'pt-BR'='pt-BR'; 'nl-NL'='nl'; 'pl'='pl'; 'ar-SA'='ar';
    'hi'='hi'; 'ja'='ja'; 'ko'='ko'; 'zh-Hans'='zh-Hans'; 'zh-Hant'='zh-Hant';
    'tr'='tr'; 'id'='id'; 'sv'='sv'
}
$completed = [Collections.Generic.List[string]]::new()
$additional = Get-Content -LiteralPath "$PSScriptRoot/additional-store-locales.json" -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($property in $additional.PSObject.Properties) { $languageMap[$property.Name] = $property.Value.nativeLanguage }
$pending = [Collections.Generic.List[string]]::new()
foreach ($locale in ($languageMap.Keys | Sort-Object)) {
    $language = $languageMap[$locale]
    $ready = $true
    foreach ($device in @('iPhone','iPad')) {
        foreach ($screen in @('dashboard','diagnosis','tools','result')) {
            $source = Join-Path $LocalizedCaptureRoot "$language/$device/$screen.png"
            if (-not (Test-Path -LiteralPath $source) -or -not (Test-Path -LiteralPath ([IO.Path]::ChangeExtension($source,'.json')))) { $ready = $false }
        }
    }
    if (-not $ready) { $pending.Add($locale); continue }
    & "$PSScriptRoot/create_optimized_screenshots.ps1" -OnlyLocale $locale -LocalizedCaptureRoot $LocalizedCaptureRoot -ReviewOutputRoot $ReviewOutputRoot
    $completed.Add($locale)
}
python "$PSScriptRoot/prepare_localized_product_pages.py" --assets $ReviewOutputRoot --output (Join-Path $ReviewOutputRoot 'custom-product-pages-plan.json')
if ($LASTEXITCODE -ne 0) { throw 'Native custom product page verification failed' }
python "$PSScriptRoot/create_store_review_gallery.py" $ReviewOutputRoot
if ($LASTEXITCODE -ne 0) { throw 'Native screenshot gallery generation failed' }
$pagePlan = Get-Content -LiteralPath (Join-Path $ReviewOutputRoot 'custom-product-pages-plan.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$pendingStoreLocales = @($pagePlan.locales | Where-Object { $_.pages.Count -eq 0 } | ForEach-Object { $_.locale })
@{reviewOnly=$true; requestedStoreLocaleCount=$pagePlan.summary.requestedStoreLocales; completedLocales=@($completed); pendingLocales=$pendingStoreLocales; mappedLocalesAwaitingCaptures=@($pending)} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $ReviewOutputRoot 'packaging-status.json') -Encoding UTF8
@"
PipeBoss AI - Native localized screenshot review package

$($completed.Count) of $($pagePlan.summary.requestedStoreLocales) requested App Store locales have native screenshot review sets.
Open index.html to compare page intent, locale and display size.

These are review assets. At the user's request, technically verified non-Duo assets may be staged in existing unsubmitted custom-page drafts for review. Translated interfaces still require full language and plumbing-safety review and inclusion in the shipping app before submission. Pro is shown and requires a subscription. Duo layouts are compositions from iPhone/iPad captures; they do not establish native Duo testing. No app or product page was submitted by this packaging process.

See custom-product-pages-plan.json and packaging-status.json for the prepared and pending locales.
"@ | Set-Content -LiteralPath (Join-Path $ReviewOutputRoot 'README.txt') -Encoding UTF8
