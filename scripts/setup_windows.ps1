param([switch]$SetupOnly)

$ErrorActionPreference = 'Stop'

function Find-Python($Path, $LauncherOptions = @()) {
    if (!$Path -or !(Test-Path -LiteralPath $Path -PathType Leaf)) { return }
    $probe = 'import json, sys, venv, ensurepip; print(json.dumps(sys.executable)) if sys.version_info[:2] == (3, 12) else sys.exit(1)'
    # An installed launcher may exist even when Python 3.12 is missing.
    $ErrorActionPreference = 'Continue'
    $found = & $Path @LauncherOptions -I -c $probe 2>$null
    if ($LASTEXITCODE -eq 0 -and $found) {
        # JSON escapes preserve paths even when Windows uses a different console encoding.
        $executable = ConvertFrom-Json -InputObject $found
        if (Test-Path -LiteralPath $executable -PathType Leaf) { return $executable }
    }
}

function Test-Pip($Python) {
    $ErrorActionPreference = 'Continue'
    & $Python -I -c 'import pip' *> $null
    return $LASTEXITCODE -eq 0
}

function Get-ProjectPython($Runtime) {
    # Use official CPython distributions for Windows from NuGet.
    $version = '3.12.10'
    $architecture = $env:PROCESSOR_ARCHITECTURE
    if ($env:PROCESSOR_ARCHITEW6432) { $architecture = $env:PROCESSOR_ARCHITEW6432 }
    $package = switch ($architecture) {
        'AMD64' { 'python' }
        'ARM64' { 'pythonarm64' }
        'x86'   { 'pythonx86' }
        default { throw "Unsupported Windows processor architecture: $architecture." }
    }
    $hashes = @{
        python      = '0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8'
        pythonarm64 = 'e397423b13b1f1db294cd822b13a695b9f95193f2dc4572ff30dd5cd83b99c37'
        pythonx86   = '49abd1c405addfd41cf955c2a2a7abcc3c3ee06e8b8013c70a71f61680aed208'
    }
    $destination = Join-Path $Runtime "$package-$version"
    $python = Join-Path $destination 'python.exe'
    if (Find-Python $python) { return $python }

    $download = Join-Path $Runtime ([guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $download | Out-Null
    try {
        $archive = Join-Path $download 'python.zip'
        $url = "https://api.nuget.org/v3-flatcontainer/$package/$version/$package.$version.nupkg"
        Write-Host "Downloading Python $version for $architecture..."
        $ProgressPreference = 'SilentlyContinue'
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        try {
            Invoke-WebRequest -Uri $url -OutFile $archive -UseBasicParsing -TimeoutSec 120
        } catch {
            throw "Python download failed. Check that this PC can reach api.nuget.org and run run.bat again. $($_.Exception.Message)"
        }
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $hashes[$package]) {
            throw 'The downloaded Python package did not match its checksum. Run run.bat again to download a fresh copy.'
        }
        $expanded = Join-Path $download 'expanded'
        Expand-Archive -LiteralPath $archive -DestinationPath $expanded
        $tools = Join-Path $expanded 'tools'
        if (!(Find-Python (Join-Path $tools 'python.exe'))) {
            throw 'The downloaded Python could not run on this PC.'
        }
        # Publish a complete runtime so an interrupted download can be retried.
        if (Test-Path -LiteralPath $destination) {
            Remove-Item -LiteralPath $destination -Recurse -Force
        }
        Move-Item -LiteralPath $tools -Destination $destination
        return $python
    } finally {
        Remove-Item -LiteralPath $download -Recurse -Force
    }
}

try {
    $project = Split-Path -Parent $PSScriptRoot
    Set-Location -LiteralPath $project
    $requirements = Join-Path $project 'backend\requirements.txt'
    $studio = Join-Path $project 'studio\index.html'
    if (!(Test-Path -LiteralPath $requirements) -or !(Test-Path -LiteralPath $studio)) {
        throw 'Project files are missing. Extract the full AI Project ZIP before running run.bat.'
    }

    $runtime = Join-Path $project '.runtime'
    New-Item -ItemType Directory -Path $runtime -Force | Out-Null
    # Two copies of the launcher must not change the same environment at once.
    try {
        $lock = [IO.File]::Open((Join-Path $runtime 'setup.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    } catch [IO.IOException] {
        throw 'Another launcher may already be preparing this folder. Wait for that window to finish.'
    }

    try {
        $environment = Join-Path $project '.venv'
        $python = Join-Path $environment 'Scripts\python.exe'
        if (!(Find-Python $python)) {
            $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'
            $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
            $basePython = Find-Python $launcher.Path @('-3.12')
            if (!$basePython) {
                $command = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue
                if ($command.Path -notlike '*\Microsoft\WindowsApps\*') {
                    $basePython = Find-Python $command.Path
                }
            }
            if (!$basePython) { $basePython = Get-ProjectPython $runtime }
            Write-Host 'Preparing the project environment...'
            & $basePython -I -m venv $environment
            if ($LASTEXITCODE -ne 0) { throw 'Could not create the project Python environment.' }
        }

        if (!(Test-Pip $python)) {
            Write-Host 'Restoring pip...'
            & $python -I -m ensurepip --upgrade
            if ($LASTEXITCODE -ne 0) { throw 'Could not restore pip.' }
        }
        Write-Host 'Checking project libraries...'
        & $python -I -m pip --disable-pip-version-check install --no-input --quiet --no-warn-script-location --only-binary=:all: -r $requirements
        if ($LASTEXITCODE -ne 0) {
            throw 'The required libraries could not be installed. Check your connection to pypi.org and run run.bat again.'
        }
        & $python -I -m pip --disable-pip-version-check check
        if ($LASTEXITCODE -ne 0) { throw 'Some installed libraries have incompatible dependencies. See the messages above.' }
    } finally {
        $lock.Dispose()
    }

    if (!$SetupOnly) {
        & $python -I (Join-Path $project 'scripts\start_studio.py')
        if ($LASTEXITCODE -ne 0) { throw 'The studio could not start. See the messages above.' }
    }
} catch {
    Write-Host "Startup stopped. $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
