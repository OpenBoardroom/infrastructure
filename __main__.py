"""Pulumi entry point: build the stack and export what other repos read."""

import pulumi

from infra.stack import build, load_config

outputs = build(load_config())
pulumi.export("hyperdrive_id", outputs.hyperdrive_id)
pulumi.export("report_hyperdrive_id", outputs.report_hyperdrive_id)
pulumi.export("backup_bucket", outputs.backup_bucket)
