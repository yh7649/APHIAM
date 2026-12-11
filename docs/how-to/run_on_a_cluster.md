# Running InMAP on a cluster

Korea at aphiam-R5 runs each scenario from 2021 to its own last period in five-year steps.
Two scenarios to 2100 are 2 x 17 years = 34 InMAP simulations, and two to 2050 are 2 x 7 =
14. On a Mac each one takes hours, so 34 of them tie up a laptop for more than a week. On
Princeton's Della they run side by side as one Slurm job array. This guide is the
step-by-step for Della. Everything runs from the APHIAM checkout on the laptop, and APHIAM
logs in to Della for you with `ssh` and `rsync`.

## One-time setup

From off campus, connect to the Princeton VPN before any of the steps below.

**1. A Python on Della.** APHIAM needs Python 3.11 or later there. A conda env works. If
you have none yet, log in with `ssh <netid>@della.princeton.edu` and make one:

```bash
module load anaconda3/2025.6
conda create -y --prefix ~/envs/aphiam python=3.11
```

**2. Settings in `.env`** (on the laptop, in the APHIAM checkout, copied from
`.env.example`):

```bash
CLUSTER_LOGIN=<netid>@della.princeton.edu
CLUSTER_ROOT=/scratch/gpfs/<group>/<your folder>   # your group's scratch folder on Della
CLUSTER_PYTHON=~/envs/aphiam/bin/python             # the env from step 1
```

`CLUSTER_LOGIN` needs the `<netid>@` part, since APHIAM also logs in to `della-vis1` as
that user. To find `CLUSTER_ROOT`, log in and list the folders you can use:

```bash
ssh <netid>@della.princeton.edu 'checkquota; ls -d /scratch/gpfs/*/'
```

`<group>` is your sponsor's group, and the folder inside it is the one your group set up for
you. Its name may not be your NetID. If you are not sure, ask your sponsor.

Runs go in `$CLUSTER_ROOT/aphiam_runs/` and APHIAM's checkout in `$CLUSTER_ROOT/APHIAM/`
([`configs/clusters/della.yaml`](../../configs/clusters/della.yaml)).

**3. One login a day.** Della asks for Duo at every new SSH login, and each command below
logs in. Add this block to `~/.ssh/config` on the laptop (`make della-setup` prints it with
your hosts filled in):

```text
Host della.princeton.edu della-vis1.princeton.edu
  ControlMaster auto
  ControlPath ~/.ssh/cm-%r@%h:%p
  ControlPersist 8h
```

The first login to each host then stays open for 8 hours, and later commands to that host
reuse it without Duo. `della-vis1` is a second host, so its first login asks for Duo once
more.

**4. Check Della.**

```bash
make della-setup
```

Run it from a commit that is on GitHub, best a tag or `main`, since Della clones APHIAM
from GitHub and checks out the laptop's commit. If the commit is on no pushed branch, setup
says so instead of printing a command that would fail.

It logs in once and checks five things: the Python, the runs folder, `umask 027` in
`~/.bashrc`, APHIAM's checkout with its `.venv`, and the InMAP install. For each one
missing it prints the one command that fixes it. Run those in order, then `make
della-setup` again until it says "Ready." Each command can be run again if it stops
partway. The two long ones (APHIAM's install and InMAP's 1.3 GB download) run on
`della-vis1`, which has internet access and is meant for large downloads. Keep the laptop
awake while they run, since a dropped connection stops them.

## Each run

```bash
make run CLUSTER=folder         # activity and emissions, then the InMAP folder, then stops
make della                      # copy the folder to Della and submit it
make della-status               # how each task stands (run it now and then)
make della-fetch                # once every task is done: copy back and collect
make correct health compare report
```

- `make run CLUSTER=folder` writes the InMAP jobs to
  `results/runs/aphiam/korea/inmap/cluster/<run ID>/` and stops. If activity and emissions
  are already done, `make inmap CLUSTER=folder` writes only the folder.
- `make della` copies the newest folder to Della and submits it. It prints the job ID. It
  submits a folder once. Run again, it refuses and points to `make della-status`, so a
  second copy of every task never runs in the same folder.
- `make della-status` prints a table with one row per task: done, running, waiting or
  failed, with Slurm's state. Each task takes hours.
- `make della-fetch` copies the outputs back and runs `aphiam cluster collect`, which checks
  every task and places the outputs in the run folder. Collect holds the run folder's lock,
  so no other command writes the folder meanwhile (aphiam-R9).
- The steps after InMAP then run as usual. The correct step reads the satellite PM2.5 in the
  folder that `APHIAM_SATELLITE_PM25_DIR` names in `.env`.

Each della target takes `FOLDER=<folder>` for a folder other than the newest, and
`DRY_RUN=1` to print its `ssh` and `rsync` commands without running them.

## When a task fails

`make della-status` shows it as failed, with Slurm's state (`TIMEOUT`, `OUT_OF_MEMORY` or
`FAILED`). `make della-fetch` brings back Slurm's logs in `logs/` and InMAP's in
`outputs/<scenario>/<year>/`, and `collect` names the failed tasks and places nothing. To
run them again in the same folder:

```bash
make della TASKS=3,7
```

If a task ran out of time or memory, raise `time` or `mem` in
`configs/clusters/della.yaml` and write a new folder instead, since the folder's job script
keeps the resources it was written with. A run that `collect` has accepted is finished.
Running it again needs a new folder.

## What the commands do

The `aphiam cluster` commands are thin wrappers around `ssh` and `rsync`
(`src/aphiam/inmap/remote.py`). They pass argument lists and never use a local shell.

| make | aphiam | What it runs |
|---|---|---|
| `della-setup` | `cluster setup` | one `ssh` that runs the checks with `bash` on Della |
| | `cluster send` | `rsync -a --chmod=o-rwx` of the folder to `$CLUSTER_ROOT/aphiam_runs/<run ID>/`, leaving out `outputs/`, what is in `logs/`, and `cluster_jobs.json` |
| | `cluster submit` | `ssh` that sets `umask 027`, removes others' access to the folder, and runs `sbatch --parsable inmap_array.sbatch` with `APHIAM_HOME` set. The job ID goes in the folder's `cluster_jobs.json` |
| `della` | `cluster run` | send, then submit |
| `della-status` | `cluster status` | `ssh` that runs `squeue` and `sacct` for the folder's job IDs |
| `della-fetch` | `cluster fetch` | `rsync -a` back, without `inputs/` and `cluster_jobs.json`, then `collect` |

The settings live in `.env` because they are each user's own (NetID, group folder), and the
repository is public. `setup` prints the `~/.ssh/config` block and never writes it, since
that file is the user's and may hold other hosts.

Each array task runs `aphiam cluster task` with the checkout in `APHIAM_HOME`. It checks its
input files against the folder's manifest and stops if the installed InMAP's release,
source commit or model data version differs from the pins (aphiam-R7). Then it runs InMAP
with `GOMAXPROCS` set to the cores Slurm gave it, and checks that the output's PM2.5
components sum to its total. `collect` checks that the run's emissions bundle is the one the
folder was written from, and that every task finished with return code 0 and left output
files that match the SHA-256 it recorded. Only then does it place the outputs, and it
records the hosts, Slurm job IDs and the code on Della under `inmap_cluster` in
`run_record.json`. A later local `aphiam run inmap` reuses the collected outputs while it
asks for the same `--iterations` and the bundle has not changed.

The cluster folder holds:

| File | What it is |
|---|---|
| `configs/<scenario>_<year>.toml` | each job's InMAP config, with placeholders the task fills in on the cluster |
| `inputs/<scenario>/<year>/` | the job's emission files, copied from the emissions bundle |
| `inmap_array.sbatch` | the Slurm job array, one task per scenario-year |
| `cluster_manifest.json` | the run ID, the code and InMAP pins, the resources and every file's SHA-256 |
| `cluster_jobs.json` | the Slurm job IDs `submit` recorded (on the laptop only) |
| `README.md` | the same steps by hand, for this folder |
| `logs/` | Slurm's logs |

## Where each thing lives

These conventions are open decisions for the project owner (aphiam-R6, aphiam-R7 and
aphiam-R8 in [`decisions.csv`](../decisions.csv)).

| What | Its source of truth | How it reaches the cluster | How it comes back |
|---|---|---|---|
| Code (APHIAM, data packages, InMAP) | GitHub, at a tag or commit | `git clone` and `git checkout` of that tag, then `make install` and `aphiam inmap` | never |
| Public inputs (InMAP data, CAPSS, OpenStreetMap, satellite PM2.5) | their publishers | each package downloads them and checks their SHA-256 | never |
| Private inputs (GCAM-KAIST databases, data shared under a data request) | the copy the owner gave us, by SHA-256 | `rsync` from the laptop | never |
| A run (configs, inputs, outputs, logs) | its run folder, named by its run ID | `make della` | `make della-fetch` |

Code is never edited on the cluster. A fix goes laptop, branch, GitHub, then a checkout of
the new tag on Della (`make della-setup` notes when Della's commit differs from the
laptop's). `/scratch/gpfs` is not backed up (to confirm), so a run is safe only once it is
back on the laptop. A run a paper uses is also copied to `/projects`, which is backed up (to
confirm).

## Permissions and keys

- `umask 027` in `~/.bashrc` on Della, and the job script and `submit` set it again. Files
  are then readable by the group, never by everyone, and never writable by anyone else.
- Never write runs or keys in shared group folders that others can write to. Copy what you
  need into your own folder, and record its SHA-256.
- The APHIAM repository is public, so cloning it needs no key. A private repository needs
  an SSH key or a read-only deploy key. Never put a token in the clone URL, since
  `.git/config` is readable by the group.
- `.env` on Della, if any, is `chmod 600`. Keys never go in job scripts, logs or run
  records. The InMAP jobs need none.

## Running GCAM-KAIST on Della

**This waits on the PIs' OK to put GCAM-KAIST on Princeton's cluster. Until then, do none
of it.** GCAM-KAIST is a separate private model, maintained elsewhere. Nothing of it goes
into this repository, and its output databases never go into any repository or release.

1. The first time, clone it into your work folder on Della with an SSH key or a read-only
   deploy key (no token in the URL):

   ```bash
   ssh <netid>@della-vis1.princeton.edu
   cd /scratch/gpfs/<group>/<netid>
   git clone <GCAM-KAIST repository URL> gcam-kaist
   ```

2. Each time before a run, pull the latest and note its commit:

   ```bash
   cd /scratch/gpfs/<group>/<netid>/gcam-kaist
   git pull
   git rev-parse HEAD
   ```

3. Build it as its own README says.
4. Run a config with an sbatch script in the same folder, such as `gcam_run.sbatch`. The
   resources are placeholders until the model's maintainers say what a run needs:

   ```bash
   #!/bin/bash
   #SBATCH --job-name=gcam-kaist
   #SBATCH --cpus-per-task=<cores>
   #SBATCH --mem=<memory>
   #SBATCH --time=<hours>:00:00
   #SBATCH --output=gcam_%j.out
   umask 027
   cd "$SLURM_SUBMIT_DIR/exe"
   ./gcam.exe -C <config>.xml
   ```

   Submit it with `sbatch gcam_run.sbatch` and watch it with `squeue --me`.
5. Copy the output database back to the laptop and drop it into `scenarios/` as now:

   ```bash
   rsync -a <netid>@della.princeton.edu:/scratch/gpfs/<group>/<netid>/gcam-kaist/output/<database>/ \
     scenarios/<label>/
   make scenarios
   ```

   Keep the commit from step 2 and the config's name with the database, so the run can name
   them.

## Della facts and their sources

Research Computing's site refused automated requests, so the Della and Slurm pages were
read through their Internet Archive copies (2026-12-06 and 2026-07-21). The data storage
pages could not be opened at all. What is known of those comes from search summaries, so it
is marked "to confirm".

From the Della page, <https://researchcomputing.princeton.edu/systems/della>:

- Log in with `ssh <YourNetID>@della.princeton.edu` for CPU jobs, with the VPN from off
  campus. The login nodes are for interactive work, compiling and submitting jobs. No jobs
  run there "other than brief tests that last no more than a few minutes".
- The main CPU nodes are 55 AMD EPYC 9654 nodes with 192 cores and 1500 GB each. There are
  also Intel Cascade Lake nodes (32 cores and 190 GB, 40 cores and 380 GB).
  `#SBATCH --constraint=amd` or `intel` picks one kind.
- CPU jobs get a QOS from their time limit: test 61 minutes, short 24 hours (300 jobs and 300
  cores per user), medium 72 hours (100 jobs, 250 cores), vlong 144 hours (40 jobs, 160
  cores). Jobs should not name a QOS. The `qos` command shows the current values.
- `della-vis1` and `della-vis2` have internet access and no scheduler. They can be used for
  "downloading large amounts of data from the internet".
- Della is down for maintenance on the second Tuesday of every month, from about 6 AM to
  2 PM, with `/scratch/gpfs` and `/projects`.
- Globus reaches Della's scratch as the collection "Princeton Della /scratch/gpfs".
- Software built on the older nodes, and pip environments with packages built from source,
  may need rebuilding on the current operating system.

From the Slurm guide, <https://researchcomputing.princeton.edu/support/knowledge-base/slurm>:

- A job array is `#SBATCH --array=0-4`. Each task gets its own `SLURM_ARRAY_TASK_ID`, and
  `%A` and `%a` in `--output` name the array job and the task.
- A multithreaded job sets `--cpus-per-task` and passes `SLURM_CPUS_PER_TASK` to the program
  (the guide's example: `export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK`).
- Set `--time` with about 20% to spare, since a job is killed at its limit.
- `/home` has a default quota of 10 to 50 GB and is "mostly for code and packages".
  `checkquota` shows usage. `/tmp` is local to a node, and `/scratch/gpfs` is shared by a
  cluster's nodes.
- `jobstats <jobid>` reports a finished job's real memory and CPU use.

To confirm (search summaries of pages that could not be opened):

- <https://researchcomputing.princeton.edu/support/knowledge-base/data-storage>: `/home` is
  backed up, except `.conda`, `.cache` and `.vscode`. `/scratch/gpfs` is not backed up, and
  finished output should be copied to `/projects` for keeping. Files in
  `/scratch/gpfs/<group>/<netid>` are not purged.
- <https://researchcomputing.princeton.edu/support/knowledge-base/recover-files>: `/home` is
  backed up about nightly. A file deleted from `/projects` stays on the backup server for 10
  days.
- <https://researchcomputing.princeton.edu/transition>: personal scratch folders moved under
  each sponsor's (`/scratch/gpfs/<group>/<netid>`). The year of that change is not clear.
- The quotas of `/scratch/gpfs` and `/projects` (`checkquota` on Della shows them).
- Whether compute nodes can reach the internet.
- Whether `della-vis1` mounts `/scratch/gpfs`, which the setup above assumes.
- The hardware and QOS figures above come from an archived copy. Check them on the live Della
  page, or with `qos` on Della, before relying on them.
- Which Python module gives Python 3.11 or later (`anaconda3/2025.6` is the Slurm guide's
  example).
