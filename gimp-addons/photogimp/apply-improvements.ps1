param([string]$ProfileRoot=(Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'GIMP/3.2'))
$ErrorActionPreference='Stop'
# Run only after saving work and closing GIMP. No other preferences are reset.
if (@(Get-Process -Name 'gimp','gimp-3','gimp-3.2' -ErrorAction SilentlyContinue).Count) {
    throw 'GIMPを終了してから実行してください。'
}
$shortcutFile=Join-Path $ProfileRoot 'shortcutsrc'
$sessionFile=Join-Path $ProfileRoot 'sessionrc'
$colorsFile=Join-Path $ProfileRoot 'five-color-slots.json'
$utf8=[Text.UTF8Encoding]::new($false)
$shortcuts=[IO.File]::ReadAllText($shortcutFile)
$session=[IO.File]::ReadAllText($sessionFile)
$key='<Primary><Alt>a'
# Include commented default assignments: comments are NOT unassigned keys.
$conflict=[regex]::Matches($shortcuts,'(?m)^\s*(?:#\s*)?\(action\s+"([^"]+)"([^\r\n]*)') | Where-Object {
    $_.Groups[1].Value -ne 'layers-new' -and $_.Groups[2].Value.Contains('"'+$key+'"')
}
if ($conflict) { throw ('Ctrl+Alt+Aの競合: '+($conflict | ForEach-Object {$_.Groups[1].Value})) }
$target='(?m)^(?:#\s*)?\(action "layers-new"[^\r\n]*'
if ([regex]::Matches($shortcuts,$target).Count -ne 1) {throw 'layers-newの行を一意に特定できません。'}
$nextShortcuts=[regex]::Replace($shortcuts,$target,'(action "layers-new" "'+$key+'")')
if ($session -notmatch '\(dockable "gimp-palette-editor"') {
    $anchor='    (gimp-toolbox'+"`n"+'        (side left))'
    $normal=$session.Replace("`r`n","`n")
    if (-not $normal.Contains($anchor)) {throw '左ツールボックスの構造が想定と異なります。sessionrcは変更しません。'}
    $dock=@'
    (gimp-dock
        (side left)
        (book
            (current-page 1)
            (dockable "gimp-palette-list"
                (tab-style name)
                (preview-size 32)
                (aux-info (show-button-bar "true")))
            (dockable "gimp-palette-editor"
                (tab-style name)
                (aux-info
                    (edit-active "false")
                    (current-data "PhotoGIMP 五色スロット")
                    (zoom-factor "4.00")))))
'@
    $nextSession=$normal.Replace($anchor,$anchor+"`n"+$dock.TrimEnd())
    $nextSession=[regex]::Replace($nextSession,'\(left-docks-width "\d+"\)','(left-docks-width "260")',1)
} else { $nextSession=$session }
if (-not (Test-Path -LiteralPath $colorsFile)) {throw '既存の五色JSONがありません。'}
$colors=([IO.File]::ReadAllText($colorsFile)|ConvertFrom-Json).colors
if ($colors.Count -notin @(5,6)) {throw '色JSONが不正です（5色または6色が必要）。'}
if ($colors.Count -eq 5) {$colors+=,@(1,1,1,1)}
# Gegl.Color.get_rgba is linear RGB. GPL stores nonlinear sRGB byte values.
function Convert-ToSrgbByte([double]$v) {
    if ($v -le 0.0031308) {$v=12.92*$v} else {$v=1.055*[Math]::Pow($v,1.0/2.4)-0.055}
    return [int][Math]::Round([Math]::Min(1,[Math]::Max(0,$v))*255)
}
$palette='GIMP Palette'+"`n"+'Name: PhotoGIMP 五色スロット'+"`n"+'Columns: 1'+"`n"+'# Managed five-color dock palette'+"`n"
for($i=0;$i -lt 6;$i++) {
    $c=$colors[$i]
    $palette+=('{0} {1} {2} 色 {3}' -f (Convert-ToSrgbByte $c[0]),(Convert-ToSrgbByte $c[1]),(Convert-ToSrgbByte $c[2]),($i+1))+"`n"
}
$paletteFile=Join-Path $ProfileRoot 'palettes/photogimp-five-color-slots.gpl'
if (Test-Path -LiteralPath $paletteFile) {throw '五色GPLが既にあります。既存パレットを確認し、配置は手動で行ってください。'}
$backup=Join-Path $ProfileRoot ('backups/improvements-'+(Get-Date -Format 'yyyyMMdd-HHmmssfff'))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
foreach($file in @($shortcutFile,$sessionFile,$colorsFile)) {Copy-Item -LiteralPath $file -Destination $backup}
New-Item -ItemType Directory -Path (Split-Path $paletteFile) -Force | Out-Null
[IO.File]::WriteAllText($paletteFile,$palette,$utf8)
[IO.File]::WriteAllText($shortcutFile,$nextShortcuts,$utf8)
[IO.File]::WriteAllText($sessionFile,$nextSession,$utf8)
Write-Output "Ctrl+Alt+A、左ドック五色タブを設定。バックアップ: $backup"
