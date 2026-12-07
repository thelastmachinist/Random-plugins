# Footage Finder installer for Windows. In PowerShell:
#
#   irm https://afedits.com/toolrepos/footage-finder/install.ps1 | iex
#
# Installs uv (which brings its own Python), downloads Footage Finder from
# github.com/thelastmachinist/random-plugins, installs what it needs, and connects it
# to Claude Desktop and/or Codex. Running it again updates to the newest version.

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'   # (Windows PowerShell's progress bar makes downloads crawl)
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $Repo = 'thelastmachinist/random-plugins'
    $ToolPath = 'davinci resolve/footage-finder'
    $Dest = Join-Path $env:LOCALAPPDATA 'footage-finder'

    function Say($text) { Write-Host ''; Write-Host $text -ForegroundColor Cyan }
    function Fail($text) { Write-Host ''; Write-Host "Install failed: $text" -ForegroundColor Red; throw $text }

    Say 'Installing Footage Finder...'

    # An update can't replace files the running tool has open.
    if ((Test-Path (Join-Path $Dest '.venv')) -and (Get-Process -Name 'claude', 'codex' -ErrorAction SilentlyContinue)) {
        Write-Host 'Quit Claude Desktop (right-click its icon by the clock, then Quit) and Codex, then press Enter.'
        [void](Read-Host)
    }

    # 1. uv
    function Find-Uv {
        $cmd = Get-Command uv -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
        foreach ($c in @("$env:USERPROFILE\.local\bin\uv.exe", "$env:USERPROFILE\.cargo\bin\uv.exe", "$env:LOCALAPPDATA\Programs\uv\uv.exe")) {
            if (Test-Path $c) { return $c }
        }
        return $null
    }
    $uv = Find-Uv
    if (-not $uv) {
        Say 'Installing uv (it sets up Python and the rest)...'
        # (in its own PowerShell, so nothing it does can end this one)
        powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
        $uv = Find-Uv
        if (-not $uv) { Fail "uv was installed but can't be found. Open a new PowerShell window and run this again." }
    }

    # 2. the tool, from the repo's default branch
    Say 'Downloading Footage Finder...'
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('footage-finder-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $tmp | Out-Null
    try {
        $zip = Join-Path $tmp 'repo.zip'
        try {
            Invoke-WebRequest -Uri "https://codeload.github.com/$Repo/zip/HEAD" -OutFile $zip -UseBasicParsing
        } catch { Fail "couldn't download it from GitHub ($($_.Exception.Message))." }
        Expand-Archive -Path $zip -DestinationPath $tmp
        $root = Get-ChildItem -Path $tmp -Directory | Select-Object -First 1
        $src = Join-Path $root.FullName $ToolPath
        if (-not (Test-Path (Join-Path $src 'pyproject.toml'))) { Fail "the download didn't contain $ToolPath." }

        New-Item -ItemType Directory -Path $Dest -Force | Out-Null
        # Replace the code but keep the installed packages (.venv), so updates are quick.
        Get-ChildItem -Path $Dest -Force | Where-Object { $_.Name -ne '.venv' } | Remove-Item -Recurse -Force
        Copy-Item -Path (Join-Path $src '*') -Destination $Dest -Recurse -Force
        Get-ChildItem -Path $src -Force -Filter '.*' | Copy-Item -Destination $Dest -Recurse -Force
    } finally {
        Remove-Item -Path $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }

    # 3. what it needs (Python, yt-dlp, ffmpeg, ...): a minute or two the first time
    Say 'Installing what it needs (a minute or two the first time)...'
    & $uv sync --directory $Dest --quiet
    if ($LASTEXITCODE -ne 0) { Fail "couldn't install its packages." }

    # 4. connect it to the AI apps
    & $uv run --directory $Dest footage-finder-setup --uv $uv
    if ($LASTEXITCODE -ne 0) { Fail 'connecting it to your AI apps went wrong (see above).' }
}
