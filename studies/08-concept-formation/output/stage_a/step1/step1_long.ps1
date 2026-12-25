# Study 08, step 1 long runs: does chaining (3+ facts) start to grow with a longer budget?
# fw-hebb, fw-delta and tf, seeds 0 and 1, 20,000 steps each on the RX 9070 XT, all with the
# easy start (first 500 steps: half the questions repeat a shown experiment), so all six train alike.
# Scored at the end with 06_accuracy.py and 17_miss_depth.py.
$py = "E:\rocm-gpu\.venv\Scripts\python.exe"
$logs = "E:\alchemy-s08"
$study = "G:\PhD-Prototype-s08\studies\08-concept-formation"
Set-Location $study
$runs = @()
foreach ($seed in "0", "1") {
    foreach ($arch in "fw-hebb", "fw-delta", "tf") {
        $runs += @{tag = "L1_" + ($arch -replace "-", "_") + "_s" + $seed; arch = $arch; seed = $seed}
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
& $py -B 06_accuracy.py @a --out "output\stage_a\step1\06_accuracy_long.txt" *> (Join-Path $logs "L1_score06.log")
& $py -B 17_miss_depth.py @a --out "output\stage_a\step1\17_miss_depth_long.txt" *> (Join-Path $logs "L1_score17.log")
Set-Content -Path (Join-Path $logs "step1_long_DONE.txt") -Value (Get-Date -Format o)
