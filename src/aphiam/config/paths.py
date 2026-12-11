"""Where APHIAM reads its settings and writes its work, all under the project root."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Region configs (each region's GCAM name and data packages), InMAP versions, and the
# clusters InMAP's jobs can run on.
CONFIGS_DIR = PROJECT_ROOT / "configs"
REGIONS_CONFIG_DIR = CONFIGS_DIR / "regions"
INMAP_CONFIG_DIR = CONFIGS_DIR / "inmap"
CLUSTER_CONFIG_DIR = CONFIGS_DIR / "clusters"

# The folder users drop GCAM scenarios into.
SCENARIOS_DIR = PROJECT_ROOT / "scenarios"

# Downloads and caches outside Git: InMAP and its data, each data package's own workspace,
# every scenario's activity table until its source changes, the command history, the
# app's own settings, and the synthetic example.
CACHE_DIR = PROJECT_ROOT / ".cache"
INMAP_CACHE_DIR = CACHE_DIR / "inmap"
PROVIDERS_CACHE_DIR = CACHE_DIR / "providers"
GCAM_ACTIVITY_CACHE_DIR = CACHE_DIR / "gcam_activity"
HISTORY_DIR = CACHE_DIR / "history"
APP_CACHE_DIR = CACHE_DIR / "app"
SYNTHETIC_DIR = CACHE_DIR / "synthetic"

# Run outputs, one folder per region unless a run names its own.
RESULTS_DIR = PROJECT_ROOT / "results"
SCENARIO_RUNS_DIR = RESULTS_DIR / "runs" / "aphiam"

# Credentials the data packages need. Never committed (see .env.example).
ENV_FILE = PROJECT_ROOT / ".env"

# Reference tables that ship with the package (concentration-response functions).
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
HEALTH_REFERENCE_DIR = PACKAGE_ROOT / "health" / "reference"
