param([switch]$ConfigureToolbox,[switch]$ConfigureFiveColorDock,[switch]$ConfigureNativePicker)
$ErrorActionPreference = 'Stop'
if (@(Get-Process -Name 'gimp','gimp-3','gimp-3.2' -ErrorAction SilentlyContinue).Count -gt 0) {
    throw '作業を保存してGIMPを終了してから実行してください。'
}
$profileRoot = Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'GIMP\3.2'
if (-not (Test-Path -LiteralPath $profileRoot)) {
    throw 'GIMP 3.2の設定がありません。GIMPを一度起動し、終了してから実行してください。'
}
$stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
foreach ($name in @('screen-separation','five-color-slots')) {
    $sourceFile = Join-Path $PSScriptRoot "plug-ins\$name\$name.py"
    if (-not (Test-Path -LiteralPath $sourceFile)) { throw "ソースがありません: $sourceFile" }
    $targetDirectory = Join-Path $profileRoot "plug-ins\$name"
    $targetFile = Join-Path $targetDirectory "$name.py"
    if (Test-Path -LiteralPath $targetFile) {
        Copy-Item -LiteralPath $targetFile -Destination "$targetFile.backup-$stamp"
    }
    New-Item -ItemType Directory -Path $targetDirectory -Force | Out-Null
    Copy-Item -LiteralPath $sourceFile -Destination $targetFile
    Write-Output "追加しました: $targetFile"
}
if ($ConfigureToolbox) {
    $configFile = Join-Path $profileRoot 'gimprc'
    if (Test-Path -LiteralPath $configFile) {
        Copy-Item -LiteralPath $configFile -Destination "$configFile.backup-$stamp"
        $content = [IO.File]::ReadAllText($configFile)
    } else { $content = "# User GIMP configuration`r`n" }
    foreach ($key in @('toolbox-color-area','toolbox-foo-area')) {
        $pattern = '(?m)^\(' + [regex]::Escape($key) + '\s+(?:yes|no)\)'
        if ([regex]::IsMatch($content, $pattern)) {
            $content = [regex]::Replace($content, $pattern, "($key no)")
        } else { $content += "`r`n($key no)`r`n" }
    }
    [IO.File]::WriteAllText($configFile, $content, [Text.UTF8Encoding]::new($false))
}
Write-Output 'GIMPを通常のWindowsアプリとして起動してください。PhotoGIMPの配置と保存色は自動で上書きしません。'
if ($ConfigureFiveColorDock) {
    & (Join-Path $PSScriptRoot 'photogimp/apply-improvements.ps1') -ProfileRoot $profileRoot
}
if ($ConfigureNativePicker) {
    & (Join-Path $PSScriptRoot 'photogimp/configure-native-picker.ps1') -ProfileRoot $profileRoot
}
