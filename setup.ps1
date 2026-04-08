# setup.ps1 — OpenClaw Data Agent Setup Script for Windows
# Run: .\setup.ps1

$ErrorActionPreference = "Stop"

function Write-Step { param([string]$msg) Write-Host "`n>> $msg" -ForegroundColor Cyan }
function Write-Ok   { param([string]$msg) Write-Host "   [OK] $msg" -ForegroundColor Green }
function Write-Warn { param([string]$msg) Write-Host "   [!] $msg" -ForegroundColor Yellow }
function Write-Err  { param([string]$msg) Write-Host "   [ERROR] $msg" -ForegroundColor Red }

Write-Host "`n============================================" -ForegroundColor Cyan
Write-Host "  OpenClaw Data Agent - Setup" -ForegroundColor Cyan
Write-Host "============================================`n" -ForegroundColor Cyan

# ── 1. Check prerequisites ──────────────────────────────────────────────────

Write-Step "Checking prerequisites..."

# Node.js
try {
    $nodeVersion = & node --version 2>&1
    if ($LASTEXITCODE -ne 0) { throw "node not found" }
    Write-Ok "Node.js $nodeVersion"
} catch {
    Write-Err "Node.js is not installed. Please install Node.js (https://nodejs.org) and re-run this script."
    exit 1
}

# Python 3.10+
try {
    $pyVersion = & python --version 2>&1
    if ($LASTEXITCODE -ne 0) { throw "python not found" }

    if ($pyVersion -match "Python (\d+)\.(\d+)") {
        $major = [int]$Matches[1]
        $minor = [int]$Matches[2]
        if ($major -lt 3 -or ($major -eq 3 -and $minor -lt 10)) {
            Write-Err "Python 3.10+ is required. Found: $pyVersion"
            exit 1
        }
    }
    Write-Ok "$pyVersion"
} catch {
    Write-Err "Python is not installed. Please install Python 3.10+ (https://python.org) and re-run this script."
    exit 1
}

# pip
try {
    $pipVersion = & pip --version 2>&1
    if ($LASTEXITCODE -ne 0) { throw "pip not found" }
    Write-Ok "pip available — $($pipVersion -split ' ' | Select-Object -First 2)"
} catch {
    Write-Err "pip is not available. Please ensure pip is installed (python -m ensurepip) and re-run this script."
    exit 1
}

# ── 2. Install OpenClaw ─────────────────────────────────────────────────────

Write-Step "Installing OpenClaw (npm)..."

try {
    npm install -g openclaw@latest 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "npm install failed" }
    Write-Ok "openclaw@latest installed globally."
} catch {
    Write-Err "Failed to install OpenClaw. Check npm permissions / network and retry."
    exit 1
}

# ── 3. Install Python dependencies ──────────────────────────────────────────

Write-Step "Installing Python dependencies..."

$reqFile = Join-Path $PSScriptRoot "requirements.txt"

if (Test-Path $reqFile) {
    try {
        pip install -r $reqFile
        if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
        Write-Ok "Python dependencies installed from requirements.txt."
    } catch {
        Write-Err "Failed to install Python dependencies. Check pip output above."
        exit 1
    }
} else {
    Write-Warn "requirements.txt not found in project directory — skipping Python dependency install."
}

# ── 4. Copy OpenClaw configuration ──────────────────────────────────────────

Write-Step "Setting up OpenClaw configuration..."

$openclawDir  = Join-Path $env:USERPROFILE ".openclaw"
$openclawDest = Join-Path $openclawDir "openclaw.json"
$openclawSrc  = Join-Path $PSScriptRoot "openclaw.json"

if (Test-Path $openclawDest) {
    Write-Ok "~/.openclaw/openclaw.json already exists — skipping copy."
} elseif (Test-Path $openclawSrc) {
    if (-not (Test-Path $openclawDir)) {
        New-Item -ItemType Directory -Path $openclawDir -Force | Out-Null
    }
    Copy-Item -Path $openclawSrc -Destination $openclawDest -Force
    Write-Ok "Copied openclaw.json -> ~/.openclaw/openclaw.json"
    Write-Warn "Update the placeholder values in $openclawDest with your actual settings."
    Write-Warn "Update the 'cwd' path in the MCP server config to match your project directory."
} else {
    Write-Warn "openclaw.json not found in project directory — skipping configuration copy."
}

# ── 5. Create .env from template ────────────────────────────────────────────

Write-Step "Setting up .env file..."

$envFile     = Join-Path $PSScriptRoot ".env"
$envExample  = Join-Path $PSScriptRoot ".env.example"

if (Test-Path $envFile) {
    Write-Ok ".env already exists — skipping."
} elseif (Test-Path $envExample) {
    Copy-Item -Path $envExample -Destination $envFile -Force
    Write-Ok "Copied .env.example -> .env"
    Write-Warn "Fill in your actual values in .env before running the agent."
} else {
    Write-Warn ".env.example not found — create a .env file manually with the required variables."
}

# ── 6. Next steps ───────────────────────────────────────────────────────────

Write-Host "`n============================================" -ForegroundColor Cyan
Write-Host "  Setup complete! Next steps:" -ForegroundColor Green
Write-Host "============================================`n" -ForegroundColor Cyan

$steps = @(
    "Edit .env with your Fabric workspace ID and Fabric agent ID.",
    "Edit ~/.openclaw/openclaw.json with your phone number, OpenRouter API key, and project path.",
    "Run:  openclaw onboard        — to set up OpenClaw.",
    "Run:  openclaw channels login  — to link WhatsApp (scan the QR code).",
    "Run:  openclaw gateway start  — to start the OpenClaw gateway.",
    "Send a WhatsApp message to test!"
)

for ($i = 0; $i -lt $steps.Count; $i++) {
    Write-Host "  $($i + 1). $($steps[$i])" -ForegroundColor Yellow
}

Write-Host ""
