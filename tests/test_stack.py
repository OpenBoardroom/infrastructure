"""Tests for the Pulumi stack, with Pulumi's mocks: no Cloudflare calls (BR-47)."""

from typing import Any, cast

import pulumi
import pulumi.runtime.rpc as rpc
import pytest


class Mocks(pulumi.runtime.Mocks):
    """Record each resource's inputs and echo them back as its state."""

    def __init__(self) -> None:
        """Start with no resources."""
        self.resources: list[pulumi.runtime.MockResourceArgs] = []

    def new_resource(self, args: pulumi.runtime.MockResourceArgs) -> tuple[str, dict[str, Any]]:
        """Echo the inputs back, with an id."""
        self.resources.append(args)
        return f"{args.name}_id", dict(cast(dict[str, Any], args.inputs))  # pyright: ignore[reportUnknownMemberType]

    def call(self, args: pulumi.runtime.MockCallArgs) -> tuple[dict[str, Any], None]:
        """No provider functions are called."""
        return {}, None


MOCKS = Mocks()
pulumi.runtime.set_mocks(MOCKS, project="openboardroom", stack="production", preview=False)

from infra.stack import StackConfig, build  # noqa: E402


def config(**overrides: Any) -> StackConfig:
    values: dict[str, Any] = {
        "account_id": "acct", "access": "direct", "host": "db.example.org", "port": 5432,
        "database": "openboardroom", "web_ro_password": pulumi.Output.secret("pw"),
        "web_report_password": pulumi.Output.secret("report-pw"),
        "retention_days": 30,
    }  # fmt: skip
    return StackConfig(**{**values, **overrides})


# Pulumi's wire marker for a secret value, from its own runtime (not a credential).
SECRET_SIG: str = rpc._special_sig_key  # pyright: ignore[reportPrivateUsage]
SECRET_VALUE: str = rpc._special_secret_sig  # pyright: ignore[reportPrivateUsage]


def settled(outputs: Any) -> pulumi.Output[Any]:
    """Resolves once every resource the stack created has registered."""
    return pulumi.Output.all(
        outputs.hyperdrive_id,
        outputs.report_hyperdrive_id,
        outputs.backup_bucket,
        outputs.retention_id,
    )


def inputs_of(suffix: str, name: str | None = None) -> dict[str, Any]:
    """The inputs of the one resource whose type ends with ``suffix`` (and named ``name``)."""
    [found] = [r for r in MOCKS.resources if r.typ.endswith(suffix) and name in (None, r.name)]
    return cast(dict[str, Any], found.inputs)  # pyright: ignore[reportUnknownMemberType]


@pulumi.runtime.test
def test_hyperdrive_points_at_the_host_as_web_ro() -> Any:
    MOCKS.resources.clear()
    outputs = build(config())

    def check(_: Any) -> None:
        wrapped = inputs_of("HyperdriveConfig", "openboardroom-web-ro")["origin"]
        # The password makes Pulumi mark the whole origin secret: it never prints.
        assert wrapped.get(SECRET_SIG) == SECRET_VALUE
        origin = wrapped["value"]
        assert origin["user"] == "web_ro"
        assert origin["host"] == "db.example.org"
        assert int(origin["port"]) == 5432
        assert origin["database"] == "openboardroom"
        assert origin["scheme"] == "postgres"
        assert origin["password"] == "pw"
        assert (
            inputs_of("HyperdriveConfig", "openboardroom-web-ro")["name"] == "openboardroom-web-ro"
        )

    return settled(outputs).apply(check)


@pulumi.runtime.test
def test_report_hyperdrive_points_at_the_host_as_web_report() -> Any:
    MOCKS.resources.clear()
    outputs = build(config())

    def check(_: Any) -> None:
        report = inputs_of("HyperdriveConfig", "openboardroom-web-report")
        read = inputs_of("HyperdriveConfig", "openboardroom-web-ro")
        assert report["name"] == "openboardroom-web-report"
        wrapped = report["origin"]
        assert wrapped.get(SECRET_SIG) == SECRET_VALUE
        origin = wrapped["value"]
        assert origin["user"] == "web_report"
        assert origin["password"] == "report-pw"
        for key in ("host", "port", "database", "scheme"):
            assert origin[key] == read["origin"]["value"][key]
        assert report["caching"]["disabled"] is True
        assert read["origin"]["value"]["user"] == "web_ro"

    return settled(outputs).apply(check)


@pulumi.runtime.test
def test_backup_bucket_expires_after_retention() -> Any:
    MOCKS.resources.clear()
    outputs = build(config(retention_days=30))

    def check(_: Any) -> None:
        assert inputs_of("R2Bucket")["name"] == "openboardroom-db-backups"
        [rule] = inputs_of("R2BucketLifecycle")["rules"]
        assert rule["enabled"] is True
        assert rule["deleteObjectsTransition"]["condition"] == {"type": "Age", "maxAge": 30 * 86400}

    return settled(outputs).apply(check)


def test_tunnel_access_is_not_built() -> None:
    with pytest.raises(ValueError, match="docs/runbooks/move-hosts.md"):
        build(config(access="tunnel"))


@pulumi.runtime.test
def test_outputs_exported() -> Any:
    MOCKS.resources.clear()
    outputs = build(config())
    return pulumi.Output.all(
        outputs.hyperdrive_id, outputs.backup_bucket, outputs.report_hyperdrive_id
    ).apply(lambda v: assert_outputs(v[0], v[1], v[2]))


def assert_outputs(hyperdrive_id: str, bucket: str, report_hyperdrive_id: str) -> None:
    assert hyperdrive_id == "openboardroom-web-ro_id"
    assert report_hyperdrive_id == "openboardroom-web-report_id"
    assert bucket == "openboardroom-db-backups"


def test_account_id_is_a_project_setting() -> None:
    # The Cloudflare provider rejects `cloudflare:accountId` (pulumi-cloudflare 6
    # takes the account per resource), so the stack reads its own setting.
    from infra.stack import load_config

    pulumi.runtime.set_config("openboardroom:accountId", "acct-123")
    pulumi.runtime.set_config("openboardroom:dbHost", "db.example.org")
    pulumi.runtime.set_config("openboardroom:webRoPassword", "pw")
    pulumi.runtime.set_config("openboardroom:webReportPassword", "report-pw")
    assert load_config().account_id == "acct-123"


def test_workflow_never_sets_provider_account_id() -> None:
    from pathlib import Path

    workflow = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "pulumi.yml"
    ).read_text()
    assert "cloudflare:accountId" not in workflow
    assert "pulumi config set accountId" in workflow


def test_workflow_sets_web_report_password() -> None:
    from pathlib import Path

    workflow = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "pulumi.yml"
    ).read_text()
    assert (
        "printf '%s' \"$WEB_REPORT_PASSWORD\" | pulumi config set --secret webReportPassword"
        in workflow
    )
    assert "WEB_REPORT_PASSWORD: ${{ secrets.WEB_REPORT_PASSWORD }}" in workflow
