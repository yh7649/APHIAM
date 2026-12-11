from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import tomllib
from types import SimpleNamespace

import geopandas as gpd
import pytest
from scipy.io import netcdf_file
from shapely.geometry import Point, box

from aphiam.health.assess import _complete_jobs
from aphiam.inmap import cluster
from aphiam.inmap.installation import file_checksum
from aphiam.inmap.jobs import load_run_jobs
from aphiam.run.providers import ProviderError
from aphiam.run.steps import run_folder_lock

STACK = {"height": 100.0, "diam": 5.0, "temp": 373.15, "velocity": 20.0}
SETTINGS = {
    "name": "global_inmap",
    "version": "v1.9.6",
    "source_commit": "7b66",
    "model_data_version": "v1.1.0",
}
CODE = {
    "aphiam_version": "1.0.0",
    "commit": "abc123",
    "tag": "v1.0.0",
    "uncommitted_changes": False,
}
SLURM = {
    "SLURM_JOB_ID": "5001",
    "SLURM_ARRAY_JOB_ID": "5000",
    "SLURM_ARRAY_TASK_ID": "0",
    "SLURM_CPUS_PER_TASK": "8",
}


@pytest.fixture(autouse=True)
def _same_code(monkeypatch) -> None:
    """The laptop and the cluster run the same commit, unless a test says otherwise."""
    monkeypatch.setattr(cluster, "code_version", lambda: dict(CODE))


def _bundle(run_dir: Path, scenarios: tuple[str, ...] = ("ref", "nz")) -> Path:
    bundle = run_dir / "emissions"
    jobs = []
    for scenario in scenarios:
        job_dir = bundle / scenario / "2021"
        (job_dir / "points").mkdir(parents=True)
        gpd.GeoDataFrame(
            {"VOC": [0.0], "NOx": [10.0], "NH3": [0.0], "SOx": [5.0], "PM2_5": [0.0], **STACK},
            geometry=[Point(127.0, 36.0)],
            crs="EPSG:4326",
        ).to_file(job_dir / "points" / "stacks.shp")
        (job_dir / "grid").mkdir()
        with netcdf_file(job_dir / "grid" / "ground.nc", mode="w") as dataset:
            dataset.createDimension("lat", 2)
            dataset.createDimension("lon", 2)
            dataset.createVariable("lat", "f", ("lat",))[:] = [35.0, 36.0]
            dataset.createVariable("lon", "f", ("lon",))[:] = [126.0, 127.0]
            dataset.createVariable("NOx", "f", ("lat", "lon"))[:] = [[1.0, 2.0], [3.0, 4.0]]
        inputs = [
            {
                "id": "points",
                "sector": "all",
                "allocation_geometry": "point",
                "format": "shapefile",
                "path": "points/stacks.shp",
                "units": "kg/year",
            },
            {
                "id": "grid",
                "sector": "all",
                "allocation_geometry": "grid",
                "format": "coards",
                "path": "grid/ground.nc",
                "units": "kg",
                "coards_year": 2021,
            },
        ]
        (job_dir / "emission_inputs.json").write_text(json.dumps({"inputs": inputs}))
        jobs.append(
            {
                "scenario": scenario,
                "year": 2021,
                "emission_inputs": f"{scenario}/2021/emission_inputs.json",
            }
        )
    (bundle / "manifest.json").write_text(
        json.dumps({"schema": "aphiam/emissions-bundle/2", "jobs": jobs})
    )
    return bundle


def _cluster_settings(**resources: object) -> dict:
    settings = cluster.load_cluster_settings("della")
    settings["resources"] = settings["resources"] | resources
    return settings


def _folder(
    tmp_path: Path, num_iterations: int = 0, run_id: str = "korea_test", **resources: object
) -> Path:
    run_dir = tmp_path / "run"
    bundle = run_dir / "emissions"
    return cluster.write_folder(
        bundle if bundle.is_dir() else _bundle(run_dir),
        run_dir,
        region="korea",
        inmap_settings=SETTINGS,
        cluster=_cluster_settings(**resources),
        num_iterations=num_iterations,
        run_id=run_id,
    )


def _installation(tmp_path: Path, **changes: str) -> Path:
    """An InMAP install as `aphiam inmap` records it on the cluster."""
    home = tmp_path / "cluster_inmap"
    home.mkdir(exist_ok=True)
    executable = home / "inmap-v1.9.6-linux-amd64"
    executable.write_text("binary")
    executable.chmod(0o755)
    files = {}
    for key, name in {
        "inmap_data": "InMAPData_v1.0.0.ncf",
        "variable_grid_data": "global_inmap_004x003_v1.1.0.gob",
        "population_file": "Pop.ncf",
        "mortality_rate_file": "unused_mortality.shp",
    }.items():
        (home / name).write_text("placeholder")
        files[key] = str(home / name)
    manifest = {
        "executable": str(executable),
        "executable_asset": executable.name,
        "executable_sha256": file_checksum(executable),
        "requested_version": "v1.9.6",
        "source_commit": "7b66",
        "model_data_version": "v1.1.0",
        **files,
        **changes,
    }
    path = home / "installation_manifest.json"
    path.write_text(json.dumps(manifest))
    return path


# InMAP logs an iteration at most every 2 s, so a fixed run of 5000 can end its log at 4998.
LOG = (
    "2026/12/11 10:00:00 iteration 1     walltime=0.001h  Δwalltime=0.75s\n"
    "Percent change since last convergence check:\n"
    "2026/12/11 10:30:00 iteration {last}  walltime=0.5h  Δwalltime=0.75s\n"
    "2026/12/11 10:30:01 Elapsed time: 0.500000 hours\n"
)


def _fake_inmap(monkeypatch, calls: list[dict], last: int = 2400) -> None:
    """Stand in for InMAP: write a valid output and a log where the config says."""
    monkeypatch.setattr("aphiam.inmap.runner.executable_version", lambda _: "InMAP v1.9.0")

    def run(command, **kwargs):
        config = tomllib.loads(Path(command[-1].split("=", 1)[1]).read_text())
        calls.append({"config": config, "env": kwargs["env"]})
        output = Path(config["OutputFile"])
        gpd.GeoDataFrame(
            {
                "PrimPM25": [1.0, 2.0],
                "pSO4": [0.5, 0.5],
                "pNO3": [0.5, 0.5],
                "pNH4": [0.0, 0.0],
                "SOA": [0.0, 0.0],
                "TotalPM25": [2.0, 3.0],
                "TotalPop": [100.0, 300.0],
            },
            geometry=[box(126.0, 35.0, 127.0, 36.0), box(127.0, 35.0, 128.0, 36.0)],
            crs="EPSG:4326",
        ).to_file(output)
        Path(config["LogFile"]).write_text(LOG.format(last=last))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("aphiam.inmap.runner.subprocess.run", run)


def _run_tasks(
    tmp_path: Path, monkeypatch, folder: Path, tasks=(0, 1), last: int = 2400
) -> list[dict]:
    calls: list[dict] = []
    _fake_inmap(monkeypatch, calls, last)
    installation = _installation(tmp_path)
    for index in tasks:
        environ = SLURM | {"SLURM_ARRAY_TASK_ID": str(index), "SLURM_JOB_ID": f"500{index + 1}"}
        cluster.run_task(folder, index, installation_path=installation, environ=environ)
    return calls


def test_folder_holds_configs_inputs_script_and_hashes(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    assert folder == tmp_path / "run" / "inmap" / "cluster" / "korea_test"
    manifest = json.loads((folder / "cluster_manifest.json").read_text())
    assert [(job["index"], job["scenario"]) for job in manifest["jobs"]] == [(0, "nz"), (1, "ref")]
    # Every file but the manifest, with its SHA-256.
    for name, digest in manifest["files"].items():
        assert file_checksum(folder / name) == digest
    assert "inputs/ref/2021/point/stacks.dbf" in manifest["files"]
    assert "inputs/ref/2021/grid/ground.nc" in manifest["files"]
    assert {"inmap_array.sbatch", "README.md", "configs/ref_2021.toml"} <= set(manifest["files"])
    assert manifest["inmap"]["version"] == "v1.9.6" and manifest["solver_mode"] == (
        "automatic_convergence"
    )
    # The config names the cluster's files by placeholder and no path of this machine.
    config = (folder / "configs" / "ref_2021.toml").read_text()
    assert str(tmp_path) not in config
    assert '"@APHIAM_FOLDER@/inputs/ref/2021/point/stacks.shp"' in config
    assert 'InMAPData = "@INMAP_DATA@"' in config
    assert '"@APHIAM_FOLDER@/outputs/ref/2021/concentrations.shp"' in config
    assert "NumIterations = 0" in config
    # Slurm makes no log folder, so the folder brings one.
    assert (folder / "logs").is_dir()
    script = (folder / "inmap_array.sbatch").read_text()
    for line in (
        "#SBATCH --array=0-1",
        "#SBATCH --cpus-per-task=8",
        "#SBATCH --mem=32G",
        "#SBATCH --time=24:00:00",
        "#SBATCH --output=logs/%A_%a.out",
        "umask 027",
        'export GOMAXPROCS="${SLURM_CPUS_PER_TASK:-1}"',
        'cluster task "$PWD" "$SLURM_ARRAY_TASK_ID"',
    ):
        assert line in script
    assert "--account" not in script and "--partition" not in script
    # The README goes to the cluster, so it names no path of this machine.
    readme = (folder / "README.md").read_text()
    assert str(tmp_path) not in readme and "sbatch inmap_array.sbatch" in readme
    assert "rsync -a --chmod=o-rwx <this folder on the laptop>/" in readme
    assert "aphiam cluster collect <this folder on the laptop>" in readme
    # After collect come all the steps after InMAP, the correct step first.
    later = [line.split()[2] for line in readme.splitlines() if line.startswith("aphiam run ")]
    assert later == ["correct", "health", "compare", "report"]
    assert "--run-dir <the run folder on the laptop>" in readme
    # A rerun is a new run ID: the same one is refused.
    with pytest.raises(cluster.ClusterError, match="new run ID"):
        cluster.write_folder(
            tmp_path / "run" / "emissions",
            tmp_path / "run",
            region="korea",
            inmap_settings=SETTINGS,
            cluster=_cluster_settings(),
            run_id="korea_test",
        )


def test_optional_account_and_bad_resources(tmp_path: Path) -> None:
    script = cluster.sbatch_script("x", 3, _cluster_settings(account="group", partition="cpu"))
    assert "#SBATCH --account=group" in script and "#SBATCH --partition=cpu" in script
    bad = tmp_path / "bad.yaml"
    bad.write_text("scheduler: slurm\nresources: {cpus_per_task: 8, mem: lots, time: '1:00:00'}\n")
    with pytest.raises(cluster.ClusterError, match="resources.mem"):
        cluster.load_cluster_settings(str(bad))


def test_task_fills_in_the_cluster_paths_and_records_slurm(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    calls = _run_tasks(tmp_path, monkeypatch, folder, tasks=(1,))
    config = calls[0]["config"]
    assert config["InMAPData"].endswith("cluster_inmap/InMAPData_v1.0.0.ncf")
    assert config["EmissionsShapefiles"] == [f"{folder}/inputs/ref/2021/point/stacks.shp"]
    assert calls[0]["env"]["GOMAXPROCS"] == "8"
    state = json.loads((folder / "outputs" / "ref" / "2021" / "run_state.json").read_text())
    assert state["status"] == "complete" and state["converged"]
    task = state["cluster"]
    assert task["slurm_array_job_id"] == "5000" and task["slurm_job_id"] == "5002"
    assert task["last_logged_iteration"] == 2400 and task["convergence_checks"] == 1
    assert "outputs/ref/2021/concentrations.dbf" in task["output_sha256"]
    assert task["installation"]["variable_grid_data"] == "global_inmap_004x003_v1.1.0.gob"


def test_task_refuses_another_inmap_or_changed_inputs(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    _fake_inmap(monkeypatch, [])
    other = _installation(tmp_path, model_data_version="v1.0.0")
    with pytest.raises(cluster.ClusterError, match="not the one the folder was written for"):
        cluster.run_task(folder, 0, installation_path=other, environ=SLURM)
    (folder / "inputs" / "nz" / "2021" / "grid" / "ground.nc").write_bytes(b"cut short")
    with pytest.raises(cluster.ClusterError, match="Copy the folder again"):
        cluster.run_task(folder, 0, installation_path=_installation(tmp_path), environ=SLURM)


def test_collect_places_outputs_as_a_local_run_would(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, folder)
    result = cluster.collect(folder)
    run_dir = tmp_path / "run"
    assert result["jobs"] == 2 and not result["warnings"]
    for scenario in ("ref", "nz"):
        target = run_dir / "inmap" / "outputs" / scenario / "2021"
        assert (target / "concentrations.shp").is_file() and (target / "stdout.log").is_file()
    # The health step reads them without a local InMAP.
    executable, jobs, manifest = load_run_jobs(run_dir / "inmap" / "run_jobs.json")
    assert executable is None and manifest["executed_on"] == "cluster"
    assert (
        jobs[0]["output"] == run_dir / "inmap" / "outputs" / "nz" / "2021" / "concentrations.shp"
    )
    assert jobs[0]["emission_files"][1] == folder / "inputs" / "nz" / "2021" / "grid" / "ground.nc"
    complete, _ = _complete_jobs(run_dir / "inmap" / "run_jobs.json")
    assert len(complete) == 2
    record = json.loads((run_dir / "run_record.json").read_text())["inmap_cluster"]
    assert record["run_id"] == "korea_test" and record["slurm_array_job_ids"] == ["5000"]
    assert record["folder"] == "inmap/cluster/korea_test"
    assert [task["slurm_job_id"] for task in record["tasks"]] == ["5001", "5002"]
    summary = json.loads((run_dir / "inmap" / "run_summary.json").read_text())
    assert summary["all_complete"] and summary["runs"][0]["output"].startswith(str(run_dir))


def test_collect_waits_for_a_command_writing_the_run(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, folder)
    with run_folder_lock(tmp_path / "run"):
        with pytest.raises(ProviderError, match="another aphiam command is writing"):
            cluster.collect(folder)
    assert not (tmp_path / "run" / "inmap" / "outputs").exists()
    assert cluster.collect(folder)["jobs"] == 2
    # A mistyped --run-dir is refused without making the folder.
    with pytest.raises(cluster.ClusterError, match="not a run folder"):
        cluster.collect(folder, tmp_path / "no-such-run")
    assert not (tmp_path / "no-such-run").exists()


def test_collect_names_a_missing_task_and_places_nothing(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, folder, tasks=(0,))
    with pytest.raises(cluster.ClusterError, match=re.escape("sbatch --array=1 ")):
        cluster.collect(folder)
    assert not (tmp_path / "run" / "inmap" / "outputs").exists()
    assert not (tmp_path / "run" / "inmap" / "run_jobs.json").exists()


def test_collect_catches_an_output_changed_after_the_task(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, folder)
    dbf = folder / "outputs" / "nz" / "2021" / "concentrations.dbf"
    dbf.write_bytes(dbf.read_bytes()[:-20])
    with pytest.raises(cluster.ClusterError, match=r"task 0 \(nz_2021\): output files missing"):
        cluster.collect(folder)


def test_collect_warns_when_the_cluster_ran_other_code(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    monkeypatch.setattr(cluster, "code_version", lambda: CODE | {"commit": "def456"})
    _run_tasks(tmp_path, monkeypatch, folder)
    warnings = cluster.collect(folder)["warnings"]
    assert warnings and "abc123" in warnings[0] and "def456" in warnings[0]
    record = json.loads((tmp_path / "run" / "run_record.json").read_text())["inmap_cluster"]
    assert record["warnings"] == warnings


def _region(tmp_path: Path, monkeypatch):
    """A region whose emissions bundle is read as written, without its package."""
    from aphiam.run import steps
    from aphiam.run.providers import Provider, Region

    provider = Provider(
        role="emissions",
        package="pkg",
        source="git+https://example.org/pkg.git@" + "a" * 40,
        commit="a" * 40,
        command=("pkg",),
        home_env="PKG_HOME",
        schema="aphiam/emissions-bundle/2",
    )
    monkeypatch.setattr(
        steps,
        "read_manifest",
        lambda _p, folder, **_: json.loads((folder / "manifest.json").read_text()),
    )
    return Region("r", "Region", tmp_path / "r.yaml", {"emissions": provider}, {})


def test_a_run_with_cluster_folder_stops_after_writing_it(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from aphiam.run import steps

    run_dir = tmp_path / "run"
    _bundle(run_dir)
    region = _region(tmp_path, monkeypatch)
    options = steps.RunOptions(run_dir=run_dir, cluster="folder", reference="ref", keep=())
    steps.run_steps(region, ("inmap", "health", "report"), options)
    folders = list((run_dir / "inmap" / "cluster").iterdir())
    assert len(folders) == 1 and (folders[0] / "inmap_array.sbatch").is_file()
    out = capsys.readouterr().out
    assert "stopped before health, report" in out
    assert "run `aphiam run health`, then `aphiam run report`." in out
    # Nothing was removed, though --keep named nothing: health still needs what is there.
    assert (run_dir / "emissions" / "manifest.json").is_file()
    record = json.loads((run_dir / "run_record.json").read_text())
    assert record["options"]["inmap_cluster_folder"] == f"inmap/cluster/{folders[0].name}"


def test_the_command_line_collects_and_says_what_is_missing(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from aphiam.run import cli

    folder = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, folder, tasks=(1,))
    with pytest.raises(SystemExit, match="1 of 2 tasks of korea_test cannot be collected"):
        cli.main(["cluster", "collect", str(folder)])
    _run_tasks(tmp_path, monkeypatch, folder, tasks=(0,))
    cli.main(["cluster", "collect", str(folder)])
    out = capsys.readouterr().out
    run_dir = (tmp_path / "run").resolve()
    assert (
        f"`aphiam run correct --region korea --run-dir {run_dir}`, then `aphiam run health" in out
    )
    args = cli.build_parser().parse_args(["run", "inmap", "--cluster", "folder"])
    assert args.cluster == "folder" and args.cluster_config == "della"


def test_a_fixed_run_whose_log_ends_short_of_its_iterations_is_collected(
    tmp_path: Path, monkeypatch
) -> None:
    folder = _folder(tmp_path, num_iterations=5000)
    assert "NumIterations = 5000" in (folder / "configs" / "ref_2021.toml").read_text()
    _run_tasks(tmp_path, monkeypatch, folder, last=4998)
    assert cluster.collect(folder)["jobs"] == 2
    record = json.loads((tmp_path / "run" / "run_record.json").read_text())["inmap_cluster"]
    assert [task["last_logged_iteration"] for task in record["tasks"]] == [4998, 4998]


def test_a_task_run_again_always_runs_inmap(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, folder)
    dbf = folder / "outputs" / "nz" / "2021" / "concentrations.dbf"
    dbf.write_bytes(dbf.read_bytes()[:-20])
    with pytest.raises(cluster.ClusterError, match="output files missing or changed"):
        cluster.collect(folder)
    # As collect advises: run task 0 again. InMAP runs and writes a fresh output.
    calls = _run_tasks(tmp_path, monkeypatch, folder, tasks=(0,))
    assert len(calls) == 1
    assert cluster.collect(folder)["jobs"] == 2


def test_collect_refuses_when_the_emissions_bundle_changed(tmp_path: Path, monkeypatch) -> None:
    folder = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, folder)
    inputs = tmp_path / "run" / "emissions" / "ref" / "2021" / "emission_inputs.json"
    inputs.write_text(inputs.read_text().replace("kg/year", "t/year"))
    with pytest.raises(cluster.ClusterError, match="ref/2021/emission_inputs.json"):
        cluster.collect(folder)
    assert not (tmp_path / "run" / "inmap" / "outputs").exists()
    manifest = tmp_path / "run" / "emissions" / "manifest.json"
    inputs.write_text(inputs.read_text().replace("t/year", "kg/year"))
    manifest.write_text(manifest.read_text() + "\n")
    with pytest.raises(cluster.ClusterError, match="aphiam run inmap --cluster folder"):
        cluster.collect(folder)


def test_collect_warns_about_uncommitted_or_untagged_code(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cluster, "code_version", lambda: CODE | {"uncommitted_changes": True})
    folder = _folder(tmp_path)
    monkeypatch.setattr(cluster, "code_version", lambda: CODE | {"tag": None})
    _run_tasks(tmp_path, monkeypatch, folder)
    warnings = cluster.collect(folder)["warnings"]
    assert any("written by a checkout with uncommitted changes" in w for w in warnings)
    assert any("no tag: ['abc123']" in w for w in warnings)


def test_a_second_collected_run_keeps_the_first_runs_record(tmp_path: Path, monkeypatch) -> None:
    first = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, first)
    cluster.collect(first)
    second = _folder(tmp_path, run_id="korea_second")
    _run_tasks(tmp_path, monkeypatch, second)
    result = cluster.collect(second)
    assert sorted(result["replaced"]) == ["nz_2021", "ref_2021"]
    record = json.loads((tmp_path / "run" / "run_record.json").read_text())
    assert record["inmap_cluster"]["run_id"] == "korea_second"
    assert [run["run_id"] for run in record["inmap_cluster_earlier"]] == ["korea_test"]
    # The first run's own outputs stay in its cluster folder.
    assert (first / "outputs" / "nz" / "2021" / "concentrations.shp").is_file()


def _collected(tmp_path: Path, monkeypatch) -> tuple[Path, list[dict]]:
    """A collected cluster run, and the calls a local InMAP step makes after it."""
    from aphiam.inmap import jobs

    folder = _folder(tmp_path)
    _run_tasks(tmp_path, monkeypatch, folder)
    cluster.collect(folder)
    record_path = tmp_path / "run" / "run_record.json"
    record = json.loads(record_path.read_text())
    record["options"] = {"inmap_cluster_folder": "inmap/cluster/korea_test"}
    record_path.write_text(json.dumps(record))
    calls: list[dict] = []
    _fake_inmap(monkeypatch, calls)
    monkeypatch.setattr(jobs, "DEFAULT_INSTALLATION_MANIFEST", _installation(tmp_path))
    return tmp_path / "run", calls


def test_a_local_inmap_step_reuses_the_collected_outputs(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from aphiam.run import steps

    run_dir, calls = _collected(tmp_path, monkeypatch)
    region = _region(tmp_path, monkeypatch)
    steps.inmap(region, steps.RunOptions(run_dir=run_dir, reference="ref"))
    assert not calls
    assert "inmap: reusing the outputs collected from korea_test" in capsys.readouterr().out
    manifest = json.loads((run_dir / "inmap" / "run_jobs.json").read_text())
    assert manifest["executed_on"] == "cluster"
    record = json.loads((run_dir / "run_record.json").read_text())
    assert record["inmap_cluster"]["run_id"] == "korea_test"


def test_a_local_inmap_step_reuses_the_outputs_after_the_folder_is_deleted(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from aphiam.run import steps

    run_dir, calls = _collected(tmp_path, monkeypatch)
    shutil.rmtree(run_dir / "inmap" / "cluster")
    steps.inmap(_region(tmp_path, monkeypatch), steps.RunOptions(run_dir=run_dir, reference="ref"))
    assert not calls
    assert "inmap: reusing the outputs collected from korea_test" in capsys.readouterr().out


@pytest.mark.parametrize(
    "why, message",
    [
        ("bundle changed", "the emissions bundle changed"),
        ("iterations", "it ran with --iterations 0 and this step asks for 5"),
        ("forced", "--keep leaves InMAP out"),
    ],
)
def test_a_local_inmap_step_that_runs_retires_the_cluster_record(
    tmp_path: Path, monkeypatch, capsys, why: str, message: str
) -> None:
    from aphiam.run import steps

    run_dir, calls = _collected(tmp_path, monkeypatch)
    region = _region(tmp_path, monkeypatch)
    keep, iterations = steps.DEFAULT_KEEP, 0
    if why == "bundle changed":
        manifest = run_dir / "emissions" / "manifest.json"
        manifest.write_text(manifest.read_text() + "\n")
    elif why == "iterations":
        iterations = 5
    else:
        keep = ("activity", "emissions")  # InMAP left out of --keep runs again
    options = steps.RunOptions(run_dir=run_dir, reference="ref", keep=keep, iterations=iterations)
    steps.inmap(region, options)
    assert len(calls) == 2
    out = capsys.readouterr().out
    assert f"inmap: not reusing the outputs collected from korea_test: {message}" in out
    manifest = json.loads((run_dir / "inmap" / "run_jobs.json").read_text())
    assert manifest.get("executed_on") != "cluster"
    record = json.loads((run_dir / "run_record.json").read_text())
    assert "inmap_cluster" not in record
    assert "inmap_cluster_folder" not in record["options"]
    earlier = record["inmap_cluster_earlier"]
    assert [run["run_id"] for run in earlier] == ["korea_test"]
    assert earlier[0]["replaced_by_local_inmap_utc"]


def test_retiring_keeps_a_newer_folder_that_was_never_collected(
    tmp_path: Path, monkeypatch
) -> None:
    run_dir, _ = _collected(tmp_path, monkeypatch)
    record_path = run_dir / "run_record.json"
    record = json.loads(record_path.read_text())
    record["options"] = {"inmap_cluster_folder": "inmap/cluster/korea_second"}
    record_path.write_text(json.dumps(record))
    cluster.retire_record(run_dir)
    earlier = json.loads(record_path.read_text())["inmap_cluster_earlier"]
    assert [run.get("run_id") for run in earlier] == ["korea_test", None]
    assert earlier[1]["folder"] == "inmap/cluster/korea_second"
    assert earlier[1]["collected_utc"] is None
