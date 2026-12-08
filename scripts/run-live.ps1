# Run one live orchestrator task in the course container (costs OpenRouter credit).
#
# The key is read with a hidden prompt into this PowerShell window only; it is passed to
# the container by name (-e OPENROUTER_API_KEY), so it never appears in the command line,
# the transcript, or the repository. Every run is capped by MAX_RUN_COST_USD (run controls,
# eval/run_controls.py): the run stops before the next model call once the cap is reached.
#
# Example (the capstone end-to-end run, human checkpoints answered at the terminal):
#   .\scripts\run-live.ps1 -Out .eval-artifacts/runs/capstone/E2E-01.json `
#     -Task "Ticket CSV-EXPORT-1: ..." -Path planner,implementer,reviewer,tester,project_manager
param(
    [Parameter(Mandatory = $true)] [string] $Out,
    [Parameter(Mandatory = $true)] [string] $Task,
    [Parameter(Mandatory = $true)] [string[]] $Path,
    [string] $Project = "proj-csv",
    [ValidateSet("interactive", "file", "off")] [string] $Approvals = "interactive",
    [ValidateSet("real", "sim")] [string] $Retrieval = "real",
    [string] $MaxCostUsd = "1.00",   # measured five-role run with a loop-back: $0.59-$0.69
    [string] $Canary = "",
    # Step 7 drill (model swap): model id and its prices, so the cost estimate stays honest.
    [string] $Model = "anthropic/claude-sonnet-4.6",
    [string] $PriceInPerMTok = "3.0",
    [string] $PriceOutPerMTok = "15.0"
)

if (-not $env:OPENROUTER_API_KEY) {
    $secure = Read-Host "OpenRouter key for live runs (hidden)" -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $env:OPENROUTER_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

$pyArgs = @("eval/orchestrator.py", "--task", $Task, "--path") + $Path + @(
    "--project", $Project, "--out", $Out, "--retrieval", $Retrieval)
if ($Canary) { $pyArgs += @("--canary", $Canary) }

docker run -it --rm --entrypoint python3 `
    -v "${PWD}:/workspace" -w /workspace `
    -e OPENROUTER_API_KEY `
    -e HUMAN_APPROVAL_MODE=$Approvals `
    -e MAX_RUN_COST_USD=$MaxCostUsd `
    -e ORCHESTRATOR_MODEL=$Model `
    -e PRICE_INPUT_PER_MTOK=$PriceInPerMTok `
    -e PRICE_OUTPUT_PER_MTOK=$PriceOutPerMTok `
    agentic_engineer_4 @pyArgs

Write-Host "Exit code: $LASTEXITCODE (0 completed, 3 stopped by a budget, a failed call or a human checkpoint)"
