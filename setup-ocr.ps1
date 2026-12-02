$ErrorActionPreference = 'Stop'
$models = Join-Path $PSScriptRoot 'tessdata'
New-Item -ItemType Directory -Path $models -Force | Out-Null
foreach ($language in @('jpn', 'jpn_vert')) {
    $destination = Join-Path $models "$language.traineddata"
    Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/$language.traineddata" -OutFile "$destination.part"
    Move-Item -LiteralPath "$destination.part" -Destination $destination -Force
}
