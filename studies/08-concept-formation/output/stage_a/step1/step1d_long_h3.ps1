# Study 08, step 1d: does the 3-read memory reach the cube faster than the 20-hour transformer?
# Continue both L1b fw-delta-h3 runs (20,000 steps, easy start) for 80,000 more steps (100,000 in all),
# fresh training episodes (new data seed), plain queries, on the RX 9070 XT. Snapshots every 30 minutes
# so the cube test can be run along the way. The batch counter in the log restarts at 0 (= step 20,000).
$py = "E:\rocm-gpu\.venv\Scripts\python.exe"
$logs = "E:\alchemy-s08"
Set-Location "G:\PhD-Prototype-s08\studies\08-concept-formation"
$runs = @(
    @{tag = "L1d_fw_delta_h3_s0"; init = "L1b_fw_delta_h3_s0.pt"; seed = "0"; dseed = "100"},
    @{tag = "L1d_fw_delta_h3_s1"; init = "L1b_fw_delta_h3_s1.pt"; seed = "1"; dseed = "101"}
)
$procs = @()
foreach ($r in $runs) {
    $log = Join-Path $logs ($r.tag + ".log")
    $procs += Start-Process -FilePath $py -ArgumentList @("-B", "03_train.py", "--arch", "fw-delta-h3", "--seed", $r.seed,
        "--data-seed", $r.dseed, "--init-from", (Join-Path $logs $r.init),
        "--device", "cuda:1", "--batches", "80000", "--minutes", "600", "--threads", "2",
        "--eval-every", "4000", "--snapshot-every", "30", "--tag", $r.tag) `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err" -NoNewWindow -PassThru
}
$procs | Wait-Process
$a = @()
foreach ($r in $runs) { $a += @("--ckpt", (Join-Path $logs ($r.tag + ".pt")), "--arch", "fw-delta-h3") }
& $py -B 06_accuracy.py @a --out "output\stage_a\step1\06_accuracy_1d.txt" | Out-Null
& $py -B 17_miss_depth.py @a --out "output\stage_a\step1\17_miss_depth_1d.txt" | Out-Null
foreach ($r in $runs) {
    & $py -B 14_cube_tests.py --ckpt (Join-Path $logs ($r.tag + ".pt")) --arch "fw-delta-h3" --out ("output\stage_a\step1\14_cube_" + $r.tag + ".txt") | Out-Null
}
& $py -B 33_world_violation.py --n 2000 @a --out "output\stage_a\step1\33_world_violation_1d.txt" | Out-Null
Set-Content -Path (Join-Path $logs "step1d_DONE.txt") -Value (Get-Date -Format o)
