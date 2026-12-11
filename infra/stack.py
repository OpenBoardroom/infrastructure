"""The Pulumi stack: Cloudflare resources only (BR-47; ADR-0005).

The database host is provisioned by hand (docs/runbooks/setup-database.md) and
reached here only through config, so it can be replaced without touching this
code. Hyperdrive connects to it as ``web_ro`` (reads) and ``web_report`` (reader
reports, caching off). The R2 bucket holds the nightly
backups that the GitHub Actions workflows write.
"""

from dataclasses import dataclass
from typing import Literal

import pulumi
import pulumi_cloudflare as cloudflare

Access = Literal["direct", "tunnel"]
HYPERDRIVE_NAME = "openboardroom-web-ro"
REPORT_HYPERDRIVE_NAME = "openboardroom-web-report"
BACKUP_BUCKET = "openboardroom-db-backups"
SECONDS_PER_DAY = 86_400


@dataclass(frozen=True)
class StackConfig:
    """What the stack needs; secrets stay Outputs so they never print.

    Attributes:
        account_id: The organization's Cloudflare account.
        access: How Hyperdrive reaches the database: ``direct`` (TLS to a
            public host) or ``tunnel`` (a Cloudflare Tunnel; documented, not built).
        host: The database host, from encrypted config.
        port: The database port.
        database: The database name.
        web_ro_password: ``web_ro``'s password, from encrypted config.
        web_report_password: ``web_report``'s password, from encrypted config.
        retention_days: How long backups stay in R2.
    """

    account_id: str
    access: Access
    host: str | pulumi.Output[str]
    port: int
    database: str
    web_ro_password: pulumi.Output[str]
    web_report_password: pulumi.Output[str]
    retention_days: int


@dataclass(frozen=True)
class StackOutputs:
    """What the frontend and the backup workflows read."""

    hyperdrive_id: pulumi.Output[str]
    report_hyperdrive_id: pulumi.Output[str]
    backup_bucket: pulumi.Output[str]
    retention_id: pulumi.Output[str]


def load_config() -> StackConfig:
    """Read the stack's config; the host and password are required secrets."""
    cfg = pulumi.Config()
    access = cfg.get("access") or "direct"
    if access not in ("direct", "tunnel"):
        raise ValueError(f"access must be direct or tunnel, not {access!r}")
    return StackConfig(
        # Our own setting: the Cloudflare provider rejects `cloudflare:accountId`
        # (pulumi-cloudflare 6 takes the account on each resource).
        account_id=cfg.require("accountId"),
        access=access,
        host=cfg.require_secret("dbHost"),
        port=cfg.get_int("dbPort") or 5432,
        database=cfg.get("dbName") or "openboardroom",
        web_ro_password=cfg.require_secret("webRoPassword"),
        web_report_password=cfg.require_secret("webReportPassword"),
        retention_days=cfg.get_int("backupRetentionDays") or 30,
    )


def build(cfg: StackConfig) -> StackOutputs:
    """Create the Hyperdrive configuration and the backup bucket.

    Raises:
        ValueError: For ``tunnel`` access, which is documented but not built.
    """
    if cfg.access == "tunnel":
        raise ValueError(
            "access 'tunnel' isn't built yet; follow docs/runbooks/move-hosts.md to add a "
            "Cloudflare Tunnel and Hyperdrive's Access credentials first"
        )
    hyperdrive = cloudflare.HyperdriveConfig(
        HYPERDRIVE_NAME,
        account_id=cfg.account_id,
        name=HYPERDRIVE_NAME,
        origin=cloudflare.HyperdriveConfigOriginArgs(
            scheme="postgres",
            host=cfg.host,
            port=cfg.port,
            database=cfg.database,
            user="web_ro",
            password=cfg.web_ro_password,
        ),
    )
    # Same host and database, a different role. Caching is off: the role only inserts.
    report_hyperdrive = cloudflare.HyperdriveConfig(
        REPORT_HYPERDRIVE_NAME,
        account_id=cfg.account_id,
        name=REPORT_HYPERDRIVE_NAME,
        origin=cloudflare.HyperdriveConfigOriginArgs(
            scheme="postgres",
            host=cfg.host,
            port=cfg.port,
            database=cfg.database,
            user="web_report",
            password=cfg.web_report_password,
        ),
        caching=cloudflare.HyperdriveConfigCachingArgs(disabled=True),
    )
    bucket = cloudflare.R2Bucket(BACKUP_BUCKET, account_id=cfg.account_id, name=BACKUP_BUCKET)
    retention = cloudflare.R2BucketLifecycle(
        f"{BACKUP_BUCKET}-retention",
        account_id=cfg.account_id,
        bucket_name=bucket.name,
        rules=[
            cloudflare.R2BucketLifecycleRuleArgs(
                id="expire-old-backups",
                enabled=True,
                conditions=cloudflare.R2BucketLifecycleRuleConditionsArgs(prefix=""),
                delete_objects_transition=cloudflare.R2BucketLifecycleRuleDeleteObjectsTransitionArgs(
                    # Age is in seconds (verify against Cloudflare's R2 lifecycle API).
                    condition=cloudflare.R2BucketLifecycleRuleDeleteObjectsTransitionConditionArgs(
                        type="Age", max_age=cfg.retention_days * SECONDS_PER_DAY
                    )
                ),
            )
        ],
    )
    return StackOutputs(
        hyperdrive_id=hyperdrive.id,
        report_hyperdrive_id=report_hyperdrive.id,
        backup_bucket=bucket.name,
        retention_id=retention.id,
    )
