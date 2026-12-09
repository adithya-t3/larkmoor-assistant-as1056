"""Static checks on the bundle config. Run without a Databricks workspace."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def test_bundle_has_single_default_target():
    cfg = load(ROOT / "databricks.yml")
    targets = cfg["targets"]
    assert list(targets) == ["workshop"], "the brief asks for exactly one deployment target"
    assert targets["workshop"]["default"] is True


def test_deploy_folder_is_unique_per_participant():
    """The CI service principal is shared, so the deploy folder must carry our schema ID."""
    root = load(ROOT / "databricks.yml")["targets"]["workshop"]["workspace"]["root_path"]
    assert "${var.schema}" in root


def test_bundle_writes_only_to_own_schema():
    cfg = load(ROOT / "databricks.yml")
    assert cfg["variables"]["catalog"]["default"] == "ai_workshop"
    assert cfg["variables"]["schema"]["default"] == "as1056"


def test_bundle_creates_own_schema():
    cfg = load(ROOT / "resources" / "schema.yml")
    schema = cfg["resources"]["schemas"]["larkmoor_schema"]
    assert schema["catalog_name"] == "${var.catalog}"
    assert schema["name"] == "${var.schema}"


def test_reviewers_group_has_access():
    """Reviewer access is set per resource, never bundle-wide."""
    cfg = load(ROOT / "databricks.yml")
    bundle_groups = {p.get("group_name") for p in cfg.get("permissions", [])}
    assert "${var.reviewers_group}" not in bundle_groups, "set reviewer access on each resource instead"
    assert cfg["variables"]["reviewers_group"]["default"] == "ai-native-reviewers"


def test_reviewers_can_read_tables_and_ask_genie():
    schema = load(ROOT / "resources" / "schema.yml")["resources"]["schemas"]["larkmoor_schema"]
    assert {"principal": "${var.reviewers_group}", "privileges": ["USE_SCHEMA", "SELECT"]} in schema["grants"]
    genie = load(ROOT / "resources" / "larkmoor_genie.yml")["resources"]["genie_spaces"]["larkmoor_genie"]
    assert {"group_name": "${var.reviewers_group}", "level": "CAN_RUN"} in genie["permissions"]
    assert {"service_principal_name": "${resources.apps.mcp_app.service_principal_client_id}", "level": "CAN_RUN"} in genie["permissions"]


def test_developer_can_see_what_ci_creates():
    """CI deploys as the service principal; the developer needs access to debug."""
    cfg = load(ROOT / "databricks.yml")
    assert {"user_name": "${var.developer}", "level": "CAN_MANAGE"} in cfg["permissions"]


def test_ci_service_principal_manages_bundle():
    cfg = load(ROOT / "databricks.yml")
    assert {"service_principal_name": "${var.deployer_sp}", "level": "CAN_MANAGE"} in cfg["permissions"]
    assert re.fullmatch(r"[0-9a-f-]{36}", cfg["variables"]["deployer_sp"]["default"])


def test_ci_uses_oauth_m2m_for_the_service_principal():
    ci = load(ROOT / ".gitlab-ci.yml")
    assert ci["variables"]["DATABRICKS_AUTH_TYPE"] == "oauth-m2m"


def test_ci_binds_the_bundle_schema_before_deploy():
    """The hand-made schema is adopted by CI, and the bind target matches the bundle's schema."""
    cfg = load(ROOT / "databricks.yml")
    full_name = f'{cfg["variables"]["catalog"]["default"]}.{cfg["variables"]["schema"]["default"]}'
    script = "\n".join(load(ROOT / ".gitlab-ci.yml")["bundle_deploy"]["script"])
    assert f'bind larkmoor_schema "{full_name}"' in script
    assert script.index("bind larkmoor_schema") < script.index("databricks bundle deploy -t")


def test_pipeline_uses_bundle_schema_and_serverless():
    cfg = load(ROOT / "resources" / "larkmoor_pipeline.pipeline.yml")
    pipeline = cfg["resources"]["pipelines"]["larkmoor_pipeline"]
    assert pipeline["catalog"] == "${var.catalog}"
    assert pipeline["schema"] == "${resources.schemas.larkmoor_schema.name}"
    assert pipeline["serverless"] is True
    assert pipeline["configuration"]["source_path"] == "${var.source_path}"


SECRET_PATTERNS = [
    re.compile(r"dapi[0-9a-f]{32}"),                 # Databricks personal access token
    re.compile(r"dose[0-9a-f]{32}"),                 # Databricks OAuth secret
    re.compile(r"client_secret\s*[:=]\s*['\"]?\w{8,}"),
    re.compile(r"DATABRICKS_TOKEN\s*=\s*\S{8,}"),
]
SKIP_DIRS = {".git", ".venv", ".databricks", ".cache", "__pycache__", ".pytest_cache"}


def test_no_secrets_in_repo():
    for path in ROOT.rglob("*"):
        if not path.is_file() or SKIP_DIRS & set(path.relative_to(ROOT).parts):
            continue
        if path.suffix not in {".yml", ".yaml", ".py", ".sql", ".toml", ".md", ".json", ".cfg"}:
            continue
        text = path.read_text(errors="ignore")
        for pattern in SECRET_PATTERNS:
            assert not pattern.search(text), f"possible secret ({pattern.pattern}) in {path.relative_to(ROOT)}"
