param([string]$ProfileRoot=(Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'GIMP/3.2'))
$ErrorActionPreference='Stop'
if (@(Get-Process -Name 'gimp','gimp-3','gimp-3.2' -ErrorAction SilentlyContinue).Count) {
    throw '作業を保存してGIMPを終了してから実行してください。'
}
$file=Join-Path $ProfileRoot 'toolrc'
$text=[IO.File]::ReadAllText($file)
$pattern='(?m)^[ \t]*\(GimpToolInfo "gimp-color-picker-tool"\s+\(icon-name "gimp-tool-color-picker"\)\s+\(visible (?:yes|no)\)\)'
if ([regex]::Matches($text,$pattern).Count -ne 1){throw 'スポイト項目を一意に特定できません。'}
$next=[regex]::Replace($text,$pattern,'')
# The previous group retains Measure and other tools; only Picker leaves it.
$next=[regex]::Replace($next,'\(active-tool "gimp-color-picker-tool"\)','(active-tool "gimp-measure-tool")')
$button="`n(GimpToolInfo `"gimp-color-picker-tool`"`n    (icon-name `"gimp-tool-color-picker`")`n    (visible yes))`n"
$next=$next.Replace('(file-version 1)','(file-version 1)'+$button)
$backup=$file+'.before-native-picker-'+(Get-Date -Format 'yyyyMMdd-HHmmssfff')
Copy-Item -LiteralPath $file -Destination $backup
[IO.File]::WriteAllText($file,$next,[Text.UTF8Encoding]::new($false))
Write-Output 'スポイトをツールボックス先頭の独立ボタンとして配置しました。PhotoGIMPのIキーはそのまま使用できます。'
