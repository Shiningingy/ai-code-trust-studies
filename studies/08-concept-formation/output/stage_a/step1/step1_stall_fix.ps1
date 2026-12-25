# Study 08, step 1 diagnosis, part 2: can the stall be avoided?
# The swap test showed the starting weights cause it (seed 1 stuck, seed 6 slow).
# Fix A, easy start: for the first 500 steps half the questions repeat a shown experiment.
# Fix B, a smaller learning rate (3e-4 instead of 1e-3). 1,500 steps each, scored on the usual probe set.
$py = "E:\rocm-gpu\.venv\Scripts\python.exe"
$logs = "E:\alchemy-s08"
Set-Location "G:\PhD-Prototype-s08\studies\08-concept-formation"
$runs = @(
    @{tag = "D2_delta_s1_easy"; arch = "fw-delta"; seed = "1"; extra = @("--repeat-frac", "0.5", "--easy-steps", "500")},
    @{tag = "D2_delta_s6_easy"; arch = "fw-delta"; seed = "6"; extra = @("--repeat-frac", "0.5", "--easy-steps", "500")},
    @{tag = "D2_hebb_s1_easy";  arch = "fw-hebb";  seed = "1"; extra = @("--repeat-frac", "0.5", "--easy-steps", "500")},
    @{tag = "D2_delta_s1_lr3";  arch = "fw-delta"; seed = "1"; extra = @("--lr", "3e-4")},
    @{tag = "D2_delta_s6_lr3";  arch = "fw-delta"; seed = "6"; extra = @("--lr", "3e-4")}
)
$procs = @()
foreach ($r in $runs) {
    $log = Join-Path $logs ($r.tag + ".log")
    $procs += Start-Process -FilePath $py -ArgumentList (@("-B", "03_train.py", "--arch", $r.arch, "--seed", $r.seed,
        "--device", "cuda:1", "--batches", "1500", "--minutes", "60", "--threads", "2",
        "--eval-every", "500", "--tag", $r.tag) + $r.extra) `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err" -NoNewWindow -PassThru
}
$procs | Wait-Process
Set-Content -Path (Join-Path $logs "stall_fix_DONE.txt") -Value (Get-Date -Format o)
