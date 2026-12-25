# Study 08, step 1 diagnosis: why do the seed-1 fast-memory runs stall?
# Swap test: seed-1 starting weights with seed-0 episodes and the reverse, plus fresh seeds 3-6
# to see how often the stall happens. fw-delta only, 1,500 steps (the stall shows by step 500).
$py = "E:\rocm-gpu\.venv\Scripts\python.exe"
$logs = "E:\alchemy-s08"
Set-Location "G:\PhD-Prototype-s08\studies\08-concept-formation"
$runs = @(
    @{tag = "D1_w1_e0"; seed = "1"; data = "0"},
    @{tag = "D1_w0_e1"; seed = "0"; data = "1"},
    @{tag = "D1_w3_e3"; seed = "3"; data = "3"},
    @{tag = "D1_w4_e4"; seed = "4"; data = "4"},
    @{tag = "D1_w5_e5"; seed = "5"; data = "5"},
    @{tag = "D1_w6_e6"; seed = "6"; data = "6"}
)
$procs = @()
foreach ($r in $runs) {
    $log = Join-Path $logs ($r.tag + ".log")
    $procs += Start-Process -FilePath $py -ArgumentList @("-B", "03_train.py", "--arch", "fw-delta",
        "--seed", $r.seed, "--data-seed", $r.data,
        "--device", "cuda:1", "--batches", "1500", "--minutes", "60", "--threads", "2",
        "--eval-every", "500", "--tag", $r.tag) `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err" -NoNewWindow -PassThru
}
$procs | Wait-Process
Set-Content -Path (Join-Path $logs "stall_swap_DONE.txt") -Value (Get-Date -Format o)
