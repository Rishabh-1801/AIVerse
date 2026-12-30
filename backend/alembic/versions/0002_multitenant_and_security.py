"""Add multi-tenant organization_id columns and org_provider_keys table.

Revision ID: 0002_multitenant_security
Revises: 0001_initial
Create Date: 2026-12-29
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0002_multitenant_security"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "datasets",
    "prompt_templates",
    "experiments",
    "hallucination_analyses",
    "rag_documents",
    "research_reports",
    "api_usage",
    "audit_logs",
    "comparison_sessions",
    "feedback",
]


def _has_column(insp, table: str, column: str) -> bool:
    return any(c["name"] == column for c in insp.get_columns(table))


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    # 1. Create org_provider_keys if absent
    if "org_provider_keys" not in tables:
        op.create_table(
            "org_provider_keys",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("provider_id", sa.String(36), sa.ForeignKey("model_providers.id", ondelete="CASCADE"), nullable=False),
            sa.Column("encrypted_api_key", sa.Text(), nullable=False),
            sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("organization_id", "provider_id", name="uq_org_provider_key"),
        )
        op.create_index("ix_org_provider_keys_organization_id", "org_provider_keys", ["organization_id"])
        op.create_index("ix_org_provider_keys_provider_id", "org_provider_keys", ["provider_id"])

    # 2. Add organization_id columns idempotently to all tenant tables
    for tbl in TENANT_TABLES:
        if tbl in tables and not _has_column(insp, tbl, "organization_id"):
            op.add_column(tbl, sa.Column("organization_id", sa.String(36), nullable=True))
            op.create_index(f"ix_{tbl}_organization_id", tbl, ["organization_id"])

    # 3. Backfill organization_id from default org (if present) and migrate legacy provider keys
    default_org = bind.execute(sa.text("SELECT id FROM organizations ORDER BY created_at ASC LIMIT 1")).fetchone()
    if default_org:
        org_id = default_org[0]
        for tbl in TENANT_TABLES:
            if tbl in tables:
                bind.execute(
                    sa.text(f"UPDATE {tbl} SET organization_id = :oid WHERE organization_id IS NULL"),
                    {"oid": org_id},
                )
        # Copy existing encrypted provider keys to ALL existing orgs that lack one
        # (only migrating from legacy single-tenant column to primary org)
        if "model_providers" in tables:
            legacy_keys = bind.execute(
                sa.text("SELECT id, encrypted_api_key FROM model_providers WHERE encrypted_api_key IS NOT NULL AND encrypted_api_key != ''")
            ).fetchall()
            now_val = datetime.now(timezone.utc)
            all_orgs = bind.execute(sa.text("SELECT id FROM organizations")).fetchall()
            for (target_org_id,) in all_orgs:
                # Only migrate legacy global keys to the primary org to avoid unintended cross-org exposure
                if target_org_id != org_id:
                    continue
                for prov_id, enc_key in legacy_keys:
                    exists = bind.execute(
                        sa.text("SELECT id FROM org_provider_keys WHERE organization_id=:oid AND provider_id=:pid"),
                        {"oid": target_org_id, "pid": prov_id},
                    ).fetchone()
                    if not exists:
                        bind.execute(
                            sa.text(
                                "INSERT INTO org_provider_keys (id, organization_id, provider_id, encrypted_api_key, updated_at) "
                                "VALUES (:id, :oid, :pid, :key, :ts)"
                            ),
                            {"id": str(uuid.uuid4()), "oid": target_org_id, "pid": prov_id, "key": enc_key, "ts": now_val},
                        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())
    if "org_provider_keys" in tables:
        op.drop_table("org_provider_keys")
    for tbl in TENANT_TABLES:
        if tbl in tables and _has_column(insp, tbl, "organization_id"):
            with op.batch_alter_table(tbl) as batch_op:
                batch_op.drop_column("organization_id")
