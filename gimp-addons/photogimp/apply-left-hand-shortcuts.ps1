param(
    [string]$ShortcutFile = (Join-Path $env:APPDATA 'GIMP\3.2\shortcutsrc')
)
$ErrorActionPreference = 'Stop'
# Run only after GIMP has exited. Preserve every unrelated action and comment.
$text = [IO.File]::ReadAllText($ShortcutFile)
$changes = @(
    @{ Action='tools-by-color-select'; Key='<Shift>a' },
    @{ Action='tools-free-select'; Key='<Shift>z' }
)
foreach ($change in $changes) {
    $keyPattern = [regex]::Escape('"' + $change.Key + '"')
    $conflicts = [regex]::Matches($text, '(?m)^(?:#\s*)?\(action "([^"]+)"[^\r\n]*' + $keyPattern + '[^\r\n]*\)\r?$') |
        Where-Object { $_.Groups[1].Value -ne $change.Action }
    if ($conflicts) { throw "Candidate is assigned: $($change.Key): $($conflicts.Value -join '; ')" }
    $pattern = '(?m)^(?:#\s*)?\(action "' + [regex]::Escape($change.Action) + '"[^\r\n]*\)'
    if ([regex]::Matches($text, $pattern).Count -ne 1) { throw "Expected one action: $($change.Action)" }
    $text = [regex]::Replace($text, $pattern, ('(action "' + $change.Action + '" "' + $change.Key + '")'))
}
$stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
$backup = "$ShortcutFile.backup-left-hand-$stamp"
Copy-Item -LiteralPath $ShortcutFile -Destination $backup
[IO.File]::WriteAllText($ShortcutFile, $text, [Text.UTF8Encoding]::new($false))
Write-Output "Backup: $backup"
Write-Output 'tools-by-color-select: Shift+A; tools-free-select: Shift+Z'
