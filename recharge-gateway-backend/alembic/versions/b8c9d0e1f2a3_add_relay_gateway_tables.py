"""add relay gateway tables (api.moliply.shop)

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-01 12:30:00

Adds the 4 cohesive relay gateway tables (relay_channels, relay_api_keys,
relay_model_prices, relay_usage_logs) supporting both commercial API key
channels and OAuth/subscription reverse-proxy channels under one unified
routing, concurrency, circuit-breaker, and zero-content billing engine.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b8c9d0e1f2a3"
down_revision: Union[str, None] = "a7b8c9d0e1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "relay_channels",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=96), nullable=False),
        sa.Column("protocol", sa.String(length=24), nullable=False),
        sa.Column("auth_type", sa.String(length=24), nullable=False, server_default="api_key"),
        sa.Column("base_url", sa.String(length=256), nullable=False),
        sa.Column("api_key_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("credentials_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("proxy_url_enc", sa.Text(), nullable=False, server_default=""),
        sa.Column("models_json", sa.JSON(), nullable=False),
        sa.Column("model_map_json", sa.JSON(), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("max_concurrency", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("rpm_limit", sa.Integer(), nullable=False, server_default="120"),
        sa.Column("sticky_ttl_seconds", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("cost_multiplier", sa.Numeric(precision=8, scale=4), nullable=False, server_default="1.0000"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ACTIVE"),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cooldown_until", sa.DateTime(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.String(length=256), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_relay_channels_protocol", "relay_channels", ["protocol"])
    op.create_index("ix_relay_channels_status", "relay_channels", ["status"])

    op.create_table(
        "relay_api_keys",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key_prefix", sa.String(length=32), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("owner_email", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("order_no", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("credit_limit_usd", sa.Numeric(precision=14, scale=6), nullable=False, server_default="0"),
        sa.Column("used_usd", sa.Numeric(precision=14, scale=6), nullable=False, server_default="0"),
        sa.Column("reserved_usd", sa.Numeric(precision=14, scale=6), nullable=False, server_default="0"),
        sa.Column("rpm_limit", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("allowed_protocols", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ACTIVE"),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_hash"),
    )
    op.create_index("ix_relay_api_keys_key_hash", "relay_api_keys", ["key_hash"])
    op.create_index("ix_relay_api_keys_owner_email", "relay_api_keys", ["owner_email"])
    op.create_index("ix_relay_api_keys_order_no", "relay_api_keys", ["order_no"])
    op.create_index("ix_relay_api_keys_status", "relay_api_keys", ["status"])

    op.create_table(
        "relay_model_prices",
        sa.Column("model_pattern", sa.String(length=96), nullable=False),
        sa.Column("protocol", sa.String(length=24), nullable=False, server_default="anthropic"),
        sa.Column("input_per_1m", sa.Numeric(precision=10, scale=4), nullable=False, server_default="3.0000"),
        sa.Column("output_per_1m", sa.Numeric(precision=10, scale=4), nullable=False, server_default="15.0000"),
        sa.Column("cache_write_per_1m", sa.Numeric(precision=10, scale=4), nullable=False, server_default="3.7500"),
        sa.Column("cache_read_per_1m", sa.Numeric(precision=10, scale=4), nullable=False, server_default="0.3000"),
        sa.Column("retail_multiplier", sa.Numeric(precision=8, scale=4), nullable=False, server_default="1.0000"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.PrimaryKeyConstraint("model_pattern"),
    )

    op.create_table(
        "relay_usage_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("api_key_id", sa.Integer(), nullable=False),
        sa.Column("channel_id", sa.Integer(), nullable=True),
        sa.Column("protocol", sa.String(length=24), nullable=False),
        sa.Column("model", sa.String(length=96), nullable=False),
        sa.Column("is_stream", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status_code", sa.Integer(), nullable=False, server_default="200"),
        sa.Column("input_tokens", sa.Integer(), nullable=False, default=0, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, default=0, server_default="0"),
        sa.Column("cache_creation_tokens", sa.Integer(), nullable=False, default=0, server_default="0"),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=False, default=0, server_default="0"),
        sa.Column("cost_usd", sa.Numeric(precision=14, scale=6), nullable=False, server_default="0"),
        sa.Column("upstream_cost_usd", sa.Numeric(precision=14, scale=6), nullable=False, server_default="0"),
        sa.Column("ttft_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["api_key_id"], ["relay_api_keys.id"]),
        sa.ForeignKeyConstraint(["channel_id"], ["relay_channels.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_relay_usage_logs_api_key_id", "relay_usage_logs", ["api_key_id"])
    op.create_index("ix_relay_usage_logs_channel_id", "relay_usage_logs", ["channel_id"])
    op.create_index("ix_relay_usage_logs_model", "relay_usage_logs", ["model"])
    op.create_index("ix_relay_usage_logs_created_at", "relay_usage_logs", ["created_at"])
    op.create_index("ix_relay_usage_logs_key_created", "relay_usage_logs", ["api_key_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_relay_usage_logs_key_created", table_name="relay_usage_logs")
    op.drop_index("ix_relay_usage_logs_created_at", table_name="relay_usage_logs")
    op.drop_index("ix_relay_usage_logs_model", table_name="relay_usage_logs")
    op.drop_index("ix_relay_usage_logs_channel_id", table_name="relay_usage_logs")
    op.drop_index("ix_relay_usage_logs_api_key_id", table_name="relay_usage_logs")
    op.drop_table("relay_usage_logs")
    op.drop_table("relay_model_prices")
    op.drop_index("ix_relay_api_keys_status", table_name="relay_api_keys")
    op.drop_index("ix_relay_api_keys_order_no", table_name="relay_api_keys")
    op.drop_index("ix_relay_api_keys_owner_email", table_name="relay_api_keys")
    op.drop_index("ix_relay_api_keys_key_hash", table_name="relay_api_keys")
    op.drop_table("relay_api_keys")
    op.drop_index("ix_relay_channels_status", table_name="relay_channels")
    op.drop_index("ix_relay_channels_protocol", table_name="relay_channels")
    op.drop_table("relay_channels")
