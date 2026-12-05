# Start the harness, wait for it to answer, then open the Electron app.
# The harness is stopped again when the app window closes.
#
#   .\scripts\dev.ps1            # rebuild the GUI, then run
#   .\scripts\dev.ps1 -Build     # kept for compatibility; build always runs
#   .\scripts\dev.ps1 -Port 9000 # harness on another port (ZEN_HARNESS_URL follows)
#
# The script makes the harness's sign-in token and gives it to the harness on its standard input (never an environment
# variable or an argument). Electron's main process gets no standard input on Windows, so the app is given the token in
# a one-time file in the vault's settings folder, readable by this account only, which the app deletes after reading
# (--zen-token-file). After /health answers the script prints a link that signs a plain browser in: serve the GUI
# with `npm run serve` (and ZEN_GUI_ORIGINS=app://openzenbot,http://127.0.0.1:8080 for the harness).
#
# A key in OPENROUTER_API_KEY binds the provider at start; without one the
# harness starts unbound and the app's Settings page binds it.

param(
    [switch]$Build,
    [int]$Port = 8765,
    [int]$WaitSeconds = 330  # /health answers once every MCP server has connected or failed; paddleocr may take 300 s
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path (Join-Path $root 'node_modules'))) {
    Write-Host '== installing npm packages (node_modules is missing)'
    npm install
    if ($LASTEXITCODE -ne 0) { throw "npm install failed ($LASTEXITCODE)" }
}

Write-Host '== building the GUI'
npm run build
if ($LASTEXITCODE -ne 0) { throw "npm run build failed ($LASTEXITCODE)" }

# 32 random bytes as URL-safe base64 without padding (43 characters)
$bytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$rng.Dispose()
$token = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
[Array]::Clear($bytes, 0, $bytes.Length)

# The settings folder beside the vault, found by the app's own code, since the app is what checks the token file is
# directly in it (harness-auth.cjs tokenFromFile): ZEN_VAULT from the shell, else the repo's .env read by
# src/electron/env-file.cjs (Node's parseEnv: quotes, inline comments, export), else the default
# (src/electron/tracing-settings.cjs settingsDir). The JavaScript holds no double quote, which Windows PowerShell 5.1
# would mangle on its way to node. node writes the folder percent-encoded (plain ASCII), since PowerShell reads a
# native program's output in the console's code page (often the OEM one), which would mangle a non-ASCII path such as
# C:\Users\José.
function Get-SettingsDir([string]$EnvFile = (Join-Path $root '.env'), [string]$Base = $root) {
    $js = "const [dir, envFile, base] = process.argv.slice(1); const path = require('path'); " +
          "require(path.join(dir, 'env-file.cjs')).loadEnvFile(envFile); " +
          "process.stdout.write(encodeURIComponent(require(path.join(dir, 'tracing-settings.cjs')).settingsDir(process.env, base)));"
    $encoded = & node -e $js (Join-Path $root 'src\electron') $EnvFile $Base
    if ($LASTEXITCODE -ne 0 -or -not $encoded) { throw 'could not find the settings folder' }
    return [Uri]::UnescapeDataString(($encoded -join ''))
}

# A dev run gets its own vault unless ZEN_VAULT is set in the shell or .env (src/electron/dev-vault.cjs), so it never
# edits the installed app's bots. node writes it percent-encoded, as Get-SettingsDir does, for a non-ASCII home.
$devVault = & node (Join-Path $root 'src\electron\dev-vault.cjs') (Join-Path $root '.env') --encoded
if ($LASTEXITCODE -ne 0) { throw 'could not work out the dev vault' }
if ($devVault) { $env:ZEN_VAULT = [Uri]::UnescapeDataString(($devVault -join '')) }
Write-Host "== vault: $(if ($env:ZEN_VAULT) { $env:ZEN_VAULT } else { 'from .env' })"

$env:ZEN_PORT = "$Port"
$env:ZEN_HARNESS_URL = "http://127.0.0.1:$Port"

Write-Host "== starting the harness on $($env:ZEN_HARNESS_URL)"
# The token goes in on standard input as ASCII with no byte-order mark (Windows PowerShell 5.1 has no
# StandardInputEncoding: the process takes the console's input encoding, so that is set only while it starts).
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = (Get-Command uv).Source
$psi.Arguments = 'run python -m src.harness.main --token-stdin'
$psi.WorkingDirectory = $root
$psi.UseShellExecute = $false
$psi.RedirectStandardInput = $true
$oldEncoding = [Console]::InputEncoding
[Console]::InputEncoding = [System.Text.Encoding]::ASCII
try { $harness = [System.Diagnostics.Process]::Start($psi) } finally { [Console]::InputEncoding = $oldEncoding }
$tokenFile = $null

try {
    $harness.StandardInput.Write($token + "`n")
    $harness.StandardInput.Close()
    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    $ready = $false
    while ((Get-Date) -lt $deadline) {
        if ($harness.HasExited) { throw "the harness exited early (code $($harness.ExitCode))" }
        try {
            $r = Invoke-WebRequest -Uri "$($env:ZEN_HARNESS_URL)/health" -UseBasicParsing -TimeoutSec 2
            if ($r.StatusCode -eq 200) { $ready = $true; break }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) { throw "the harness did not answer /health within $WaitSeconds s" }
    Write-Host "== harness ready: $($r.Content)"
    Write-Host "Developer sign-in: http://127.0.0.1:8080/#token=$token"

    # the one-time file: created empty, closed to this account only, and only then filled
    $settings = Get-SettingsDir
    New-Item -ItemType Directory -Force -Path $settings | Out-Null
    $tokenFile = Join-Path $settings ('dev-token-' + (-join (1..32 | ForEach-Object { '{0:x}' -f (Get-Random -Maximum 16) })))
    New-Item -ItemType File -Path $tokenFile | Out-Null
    & icacls $tokenFile /inheritance:r /grant:r "*$([Security.Principal.WindowsIdentity]::GetCurrent().User.Value):(R,W,D)" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'could not restrict the sign-in file to this account' }
    [System.IO.File]::WriteAllText($tokenFile, $token + "`n", [System.Text.Encoding]::ASCII)

    Write-Host '== opening the app (close the window to stop everything)'
    npm start -- "--zen-token-file=$tokenFile"
}
finally {
    if ($tokenFile -and (Test-Path $tokenFile)) { Remove-Item -Force $tokenFile }
    if (-not $harness.HasExited) {
        Write-Host '== stopping the harness'
        # uv spawns python as a child; take the whole tree down
        & taskkill /PID $harness.Id /T /F | Out-Null
    }
}
