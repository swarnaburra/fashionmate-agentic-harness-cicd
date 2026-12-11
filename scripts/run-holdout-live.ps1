# Run the locked holdout set live in the course container (costs OpenRouter credit),
# then score it (deterministic checks + rubric judge).
#
# The key is read with a hidden prompt into this PowerShell window only and passed to the
# container by name, so it never appears in a command line, transcript or the repository.
# Conditions match the Module 3 holdout run (see eval/run_holdout_live.py): project
# "glamup", simulated retrieval, human checkpoints off (recorded as skipped), and a
# per-task cost cap. Tasks with an existing transcript are skipped, so a rerun resumes.
#
# Example:
#   .\scripts\run-holdout-live.ps1
#   .\scripts\run-holdout-live.ps1 -Only HO-07          # one task
param(
    [string] $OutDir = ".eval-artifacts/runs/holdout-capstone",
    [string] $MaxCostUsdPerTask = "0.80",
    [string[]] $Only = @(),
    [switch] $SkipScoring
)

if (-not $env:OPENROUTER_API_KEY) {
    $secure = Read-Host "OpenRouter key for live runs (hidden)" -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $env:OPENROUTER_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

$runArgs = @("eval/run_holdout_live.py", "--out-dir", $OutDir)
if ($Only.Count -gt 0) { $runArgs += @("--only") + $Only }

docker run -it --rm --entrypoint python3 `
    -v "${PWD}:/workspace" -w /workspace `
    -e OPENROUTER_API_KEY `
    -e HUMAN_APPROVAL_MODE=off `
    -e MAX_RUN_COST_USD=$MaxCostUsdPerTask `
    agentic_engineer_4 @runArgs

if (-not $SkipScoring) {
    docker run -it --rm --entrypoint python3 `
        -v "${PWD}:/workspace" -w /workspace `
        -e OPENROUTER_API_KEY `
        agentic_engineer_4 eval/run_holdout.py $OutDir --out "$OutDir-report.json"
}
Write-Host "Holdout transcripts: $OutDir   Report: $OutDir-report.json"
