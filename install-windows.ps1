# Installs pixelglow for the current user on Windows 10/11 (untested on real hardware):
# copies it to %LOCALAPPDATA%\pixelglow, adds a Start menu entry (so it shows up in search)
# and a `pixelglow` command. Run from this folder:
#   powershell -ExecutionPolicy Bypass -File install-windows.ps1
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$dest = Join-Path $env:LOCALAPPDATA 'pixelglow'
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item (Join-Path $here 'pixelglow.py') $dest -Force
Copy-Item (Join-Path $here 'assets\pixelglow.ico') $dest -Force
$script = Join-Path $dest 'pixelglow.py'

# Python: the py launcher if present, else python.exe
$py = (Get-Command py -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $py) { throw 'Python 3.10+ is needed: install it from python.org (tick "Add to PATH"), then run this again.' }

# The packages follow mode needs, after asking
$pkgs = 'winrt-runtime', 'winrt-Windows.Media.Control', 'winrt-Windows.Foundation',
        'winrt-Windows.Foundation.Collections', 'winrt-Windows.Storage.Streams', 'pillow'
$answer = Read-Host "Install the Python packages pixelglow uses ($($pkgs -join ', '))? [Y/n]"
if ($answer -eq '' -or $answer -match '^[Yy]') { & $py -m pip install --user @pkgs }

# A `pixelglow` command, and its folder on your PATH
$cmd = Join-Path $dest 'pixelglow.cmd'
Set-Content -Path $cmd -Encoding ASCII -Value "@`"$py`" `"$script`" %*"
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($userPath -split ';') -notcontains $dest) {
    [Environment]::SetEnvironmentVariable('Path', ($userPath.TrimEnd(';') + ';' + $dest), 'User')
}

# Start menu shortcut: in Windows Terminal if installed, else a console window
$wt = (Get-Command wt -ErrorAction SilentlyContinue).Source
$lnk = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\pixelglow.lnk'
$shell = New-Object -ComObject WScript.Shell
$s = $shell.CreateShortcut($lnk)
if ($wt) {
    $s.TargetPath = $wt
    $s.Arguments = "--title pixelglow -- `"$py`" `"$script`" --follow"
} else {
    $s.TargetPath = $py
    $s.Arguments = "`"$script`" --follow"
}
$s.WorkingDirectory = $dest
$s.IconLocation = (Join-Path $dest 'pixelglow.ico')
$s.Description = 'Synced lyrics in pixel letters for whatever is playing'
$s.Save()
Write-Host 'pixelglow is in the Start menu now (search "pixelglow"). In a new terminal: pixelglow --follow'
