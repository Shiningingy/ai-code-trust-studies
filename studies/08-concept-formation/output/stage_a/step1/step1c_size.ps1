# Study 08, step 1c: reads or size? 1 read + 4 feed-forward blocks (same parameters as 3 reads), and 4 reads
# fw-delta-h1-f4 (584,452 parameters, vs 584,580 for fw-delta-h3) and fw-delta-h4, seeds 0 and 1,
# 20,000 steps, easy start, on the RX 9070 XT. Compared with step1_long.ps1 and step1b_hops.ps1.
$py = "E:\rocm-gpu\.venv\Scripts\python.exe"
$logs = "E:\alchemy-s08"
Set-Location "G:\PhD-Prototype-s08\studies\08-concept-formation"
$runs = @()
foreach ($seed in "0", "1") {
    foreach ($arch in "fw-delta-h1-f4", "fw-delta-h4") {
        $runs += @{tag = "L1c_" + ($arch -replace "-", "_") + "_s" + $seed; arch = $arch; seed = $seed}
    }
}
$procs = @()
foreach ($r in $runs) {
    $log = Join-Path $logs ($r.tag + ".log")
    $procs += Start-Process -FilePath $py -ArgumentList @("-B", "03_train.py", "--arch", $r.arch, "--seed", $r.seed,
        "--device", "cuda:1", "--batches", "20000", "--minutes", "240", "--threads", "2",
        "--repeat-frac", "0.5", "--easy-steps", "500",
        "--eval-every", "2000", "--tag", $r.tag) `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err" -NoNewWindow -PassThru
}
$procs | Wait-Process
$a = @()
foreach ($r in $runs) { $a += @("--ckpt", (Join-Path $logs ($r.tag + ".pt")), "--arch", $r.arch) }
& $py -B 06_accuracy.py @a --out "output\stage_a\step1\06_accuracy_1c.txt" | Out-Null
& $py -B 17_miss_depth.py @a --out "output\stage_a\step1\17_miss_depth_1c.txt" | Out-Null
Set-Content -Path (Join-Path $logs "step1c_DONE.txt") -Value (Get-Date -Format o)
