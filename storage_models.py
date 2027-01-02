"""SQLAlchemy models for the bearer-service storage layer."""

from __future__ import annotations
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bearer_token_manager import build_token_prefix, hash_bearer_token, verify_bearer_token
from secret_manager import decrypt_secret_payload, encrypt_secret_payload
from storage import Base
from token_scopes import (
    TOKEN_ACCESS_POLICY_VERSION,
    deserialize_token_scopes,
    serialize_token_scopes,
)

ACCOUNT_STATUS_ACTIVE = "active"
ACCOUNT_STATUS_INACTIVE = "inactive"
ACCOUNT_STATUSES = (ACCOUNT_STATUS_ACTIVE, ACCOUNT_STATUS_INACTIVE)

CONNECTION_STATUS_ACTIVE = "active"
CONNECTION_STATUS_DISABLED = "disabled"
CONNECTION_STATUSES = (CONNECTION_STATUS_ACTIVE, CONNECTION_STATUS_DISABLED)

OAUTH_STATUS_ACTIVE = "active"
OAUTH_STATUS_DISABLED = "disabled"
OAUTH_STATUS_REVOKED = "revoked"
OAUTH_STATUS_EXPIRED = "expired"
OAUTH_STATUS_CONSUMED = "consumed"

OAUTH_CLIENT_STATUSES = (OAUTH_STATUS_ACTIVE, OAUTH_STATUS_DISABLED)
OAUTH_GRANT_STATUSES = (OAUTH_STATUS_ACTIVE, OAUTH_STATUS_REVOKED)
OAUTH_CODE_STATUSES = (OAUTH_STATUS_ACTIVE, OAUTH_STATUS_CONSUMED, OAUTH_STATUS_EXPIRED)
OAUTH_TOKEN_STATUSES = (OAUTH_STATUS_ACTIVE, OAUTH_STATUS_REVOKED, OAUTH_STATUS_EXPIRED)

TOKEN_STATUS_ACTIVE = "active"
TOKEN_STATUS_REVOKED = "revoked"
TOKEN_STATUS_EXPIRED = "expired"
TOKEN_STATUS_DISABLED = "disabled"
TOKEN_STATUSES = (TOKEN_STATUS_ACTIVE, TOKEN_STATUS_REVOKED, TOKEN_STATUS_EXPIRED, TOKEN_STATUS_DISABLED)

ACTIVATION_EVENT_INTEGRATION_FAILED = "integration_failed"
ACTIVATION_EVENT_INTEGRATION_SAVED = "integration_saved"
ACTIVATION_EVENT_TOKEN_COPIED = "token_copied"
ACTIVATION_EVENT_MOTIVATOR_SHOWN = "motivator_shown"
ACTIVATION_EVENT_EXAMPLE_COPIED = "example_copied"
ACTIVATION_EVENT_NAMES = (
    ACTIVATION_EVENT_INTEGRATION_FAILED,
    ACTIVATION_EVENT_INTEGRATION_SAVED,
    ACTIVATION_EVENT_TOKEN_COPIED,
    ACTIVATION_EVENT_MOTIVATOR_SHOWN,
    ACTIVATION_EVENT_EXAMPLE_COPIED,
)

ACTIVATION_AUTH_MODES = ("domain_api_key", "user_token", "unknown")
ACTIVATION_DEVICE_CLASSES = ("mobile", "desktop", "unknown")
ACTIVATION_REASON_CLASSES = (
    "auth_error",
    "host_resolution_error",
    "upstream_4xx",
    "upstream_5xx",
    "network",
    "internal",
    "vetmanager_error",
    "validation_error",
    "unknown",
)
ACTIVATION_COPY_KINDS = ("token", "config", "mcp_url", "unknown")

FEEDBACK_SOURCE_MODEL = "model"
FEEDBACK_SOURCE_AUTO = "auto"
FEEDBACK_SOURCE_HUMAN = "human"
FEEDBACK_SOURCE_USER_COMPLAINT = "user_complaint"
FEEDBACK_SOURCES = (
    FEEDBACK_SOURCE_MODEL,
    FEEDBACK_SOURCE_AUTO,
    FEEDBACK_SOURCE_HUMAN,
    FEEDBACK_SOURCE_USER_COMPLAINT,
)

FEEDBACK_CATEGORY_BUG = "bug"
FEEDBACK_CATEGORY_MISSING_TOOL = "missing_tool"
FEEDBACK_CATEGORY_BAD_DESCRIPTION = "bad_description"
FEEDBACK_CATEGORY_CONTRACT = "contract"
FEEDBACK_CATEGORY_PERF = "perf"
FEEDBACK_CATEGORY_DOCS = "docs"
FEEDBACK_CATEGORY_OTHER = "other"
FEEDBACK_CATEGORIES = (
    FEEDBACK_CATEGORY_BUG,
    FEEDBACK_CATEGORY_MISSING_TOOL,
    FEEDBACK_CATEGORY_BAD_DESCRIPTION,
    FEEDBACK_CATEGORY_CONTRACT,
    FEEDBACK_CATEGORY_PERF,
    FEEDBACK_CATEGORY_DOCS,
    FEEDBACK_CATEGORY_OTHER,
)

FEEDBACK_SEVERITY_LOW = "low"
FEEDBACK_SEVERITY_MEDIUM = "medium"
FEEDBACK_SEVERITY_HIGH = "high"
FEEDBACK_SEVERITIES = (
    FEEDBACK_SEVERITY_LOW,
    FEEDBACK_SEVERITY_MEDIUM,
    FEEDBACK_SEVERITY_HIGH,
)

FEEDBACK_STATUS_NEW = "new"
FEEDBACK_STATUS_GROUPED = "grouped"
FEEDBACK_STATUS_TRIAGED = "triaged"
FEEDBACK_STATUS_LINKED = "linked"
FEEDBACK_STATUS_IGNORED = "ignored"
FEEDBACK_STATUSES = (
    FEEDBACK_STATUS_NEW,
    FEEDBACK_STATUS_GROUPED,
    FEEDBACK_STATUS_TRIAGED,
    FEEDBACK_STATUS_LINKED,
    FEEDBACK_STATUS_IGNORED,
)

KNOWN_ISSUE_STATUS_OPEN = "open"
KNOWN_ISSUE_STATUS_ACKNOWLEDGED = "acknowledged"
KNOWN_ISSUE_STATUS_WORKAROUND_AVAILABLE = "workaround_available"
KNOWN_ISSUE_STATUS_FIXED = "fixed"
KNOWN_ISSUE_STATUS_WONTFIX = "wontfix"
KNOWN_ISSUE_STATUSES = (
    KNOWN_ISSUE_STATUS_OPEN,
    KNOWN_ISSUE_STATUS_ACKNOWLEDGED,
    KNOWN_ISSUE_STATUS_WORKAROUND_AVAILABLE,
    KNOWN_ISSUE_STATUS_FIXED,
    KNOWN_ISSUE_STATUS_WONTFIX,
)


class Account(Base):
    """Service account owning a Vetmanager connection and bearer tokens."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in ACCOUNT_STATUSES)})",
            name="ck_accounts_status",
        ),
        Index("ix_accounts_archived_at", "archived_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    oauth_stale_refresh_marked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)

    vetmanager_connections: Mapped[list["VetmanagerConnection"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )
    bearer_tokens: Mapped[list["ServiceBearerToken"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )
    activation_events: Mapped[list["ActivationEvent"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )


class AccountFirstSession(Base):
    """Durable first observed credential and successful actions for new accounts."""

    __tablename__ = "account_first_sessions"
    __table_args__ = (Index("ix_account_first_sessions_first_token_issued_at", "first_token_issued_at"),)

    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    first_token_issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_tool_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_report_saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ActivationEvent(Base):
    """Persisted product telemetry for activation funnel analysis."""

    __tablename__ = "activation_events"
    __table_args__ = (
        CheckConstraint(
            f"event_name IN ({', '.join(repr(s) for s in ACTIVATION_EVENT_NAMES)})",
            name="ck_activation_events_event_name",
        ),
        CheckConstraint(
            f"auth_mode IN ({', '.join(repr(s) for s in ACTIVATION_AUTH_MODES)})",
            name="ck_activation_events_auth_mode",
        ),
        CheckConstraint(
            f"device_class IN ({', '.join(repr(s) for s in ACTIVATION_DEVICE_CLASSES)})",
            name="ck_activation_events_device_class",
        ),
        CheckConstraint(
            "reason_class IS NULL OR "
            f"reason_class IN ({', '.join(repr(s) for s in ACTIVATION_REASON_CLASSES)})",
            name="ck_activation_events_reason_class",
        ),
        CheckConstraint(
            "copy_kind IS NULL OR "
            f"copy_kind IN ({', '.join(repr(s) for s in ACTIVATION_COPY_KINDS)})",
            name="ck_activation_events_copy_kind",
        ),
        Index("ix_activation_events_created_at", "created_at"),
        Index("ix_activation_events_account_created", "account_id", "created_at"),
        Index("ix_activation_events_event_created", "event_name", "created_at"),
        Index(
            "ix_activation_events_breakdown_created",
            "event_name",
            "device_class",
            "auth_mode",
            "reason_class",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_name: Mapped[str] = mapped_column(String(32), nullable=False)
    auth_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    device_class: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown")
    reason_class: Mapped[str | None] = mapped_column(String(32), nullable=True)
    copy_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    account: Mapped[Account] = relationship(back_populates="activation_events")


class VetmanagerCacheBarrier(Base):
    """Durable generation and active write count for one opaque cache tag."""

    __tablename__ = "vetmanager_cache_barriers"
    __table_args__ = (
        CheckConstraint("generation >= 0", name="ck_vm_cache_generation"),
        CheckConstraint("active_writes >= 0", name="ck_vm_cache_active_writes"),
    )

    tag_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active_writes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class GoodCombinationAttempt(Base):
    """One dispatched or potentially dispatched creation for a combination name."""

    __tablename__ = "good_combination_attempts"

    name_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(36), nullable=False)
    context_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    tag_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class SaleSettingAttempt(Base):
    """An exclusive, durable reservation for one upstream sale parameter."""

    __tablename__ = "sale_setting_attempts"

    resource_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    expected_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_catalogue_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    before_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dispatched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reserved_until: Mapped[int] = mapped_column(Integer, nullable=False)
    terminal_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    terminal_receipt: Mapped[str | None] = mapped_column(Text, nullable=True)


class VetmanagerConnection(Base):
    """Stored Vetmanager auth configuration for one service account."""

    __tablename__ = "vetmanager_connections"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in CONNECTION_STATUSES)})",
            name="ck_vetmanager_connections_status",
        ),
        Index(
            "uq_vetmanager_connections_one_active_account",
            "account_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False, index=True)
    auth_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    domain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    encrypted_credentials: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    account: Mapped[Account] = relationship(back_populates="vetmanager_connections")

    def set_credentials(self, payload: dict[str, str], *, encryption_key: str | None = None) -> None:
        """Persist Vetmanager credentials in encrypted form only."""
        self.encrypted_credentials = encrypt_secret_payload(payload, key=encryption_key)

    def get_credentials(self, *, encryption_key: str | None = None) -> dict[str, str] | None:
        """Return decrypted Vetmanager credentials if present."""
        if not self.encrypted_credentials:
            return None
        return decrypt_secret_payload(self.encrypted_credentials, key=encryption_key)


class ServiceBearerToken(Base):
    """Stored bearer token metadata; raw token must never be persisted."""

    __tablename__ = "service_bearer_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_service_bearer_tokens_token_hash"),
        UniqueConstraint("token_prefix", name="uq_service_bearer_tokens_token_prefix"),
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in TOKEN_STATUSES)})",
            name="ck_service_bearer_tokens_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    token_prefix: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    access_policy_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=TOKEN_ACCESS_POLICY_VERSION,
        server_default="1",
    )
    scopes_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_depersonalized: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="0",
    )
    allowed_ip_mask: Mapped[str] = mapped_column(
        String(64), nullable=False, default="*.*.*.*",
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped[Account] = relationship(back_populates="bearer_tokens")
    usage_stats: Mapped["TokenUsageStat | None"] = relationship(
        back_populates="bearer_token",
        cascade="all, delete-orphan",
        uselist=False,
    )
    usage_logs: Mapped[list["TokenUsageLog"]] = relationship(
        back_populates="bearer_token",
        cascade="all, delete-orphan",
    )

    def set_raw_token(self, raw_token: str) -> None:
        """Persist only token hash and safe prefix derived from raw token."""
        self.token_prefix = build_token_prefix(raw_token)
        self.token_hash = hash_bearer_token(raw_token)

    def verify_raw_token(self, raw_token: str) -> bool:
        """Verify raw bearer token against stored deterministic hash."""
        return verify_bearer_token(raw_token, self.token_hash)

    def set_scopes(self, scopes: list[str] | tuple[str, ...] | None) -> None:
        """Persist stable validated scope manifest for this token."""
        self.access_policy_version = TOKEN_ACCESS_POLICY_VERSION
        self.scopes_json = serialize_token_scopes(scopes)

    def get_scopes(self) -> list[str]:
        """Return scope manifest, falling back to legacy full-access policy."""
        return deserialize_token_scopes(self.scopes_json)

    def is_revoked(self) -> bool:
        """Return True when token has already been revoked."""
        return self.status == TOKEN_STATUS_REVOKED or self.revoked_at is not None

    def is_expired(self, *, now: datetime | None = None) -> bool:
        """Return True when expiry timestamp is in the past."""
        if self.expires_at is None:
            return False
        current_time = now or datetime.now(timezone.utc)
        expires_at = self.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return expires_at <= current_time

    def sync_status(self, *, now: datetime | None = None) -> str:
        """Synchronize derived token status from revoke/expiry state."""
        if self.is_revoked():
            self.status = TOKEN_STATUS_REVOKED
            return self.status
        if self.is_expired(now=now):
            self.status = TOKEN_STATUS_EXPIRED
            return self.status
        return self.status

    def is_active(self, *, now: datetime | None = None) -> bool:
        """Return True only for non-expired, non-revoked active tokens."""
        return self.sync_status(now=now) == TOKEN_STATUS_ACTIVE

    def revoke(self, *, revoked_at: datetime | None = None) -> None:
        """Revoke token immediately and persist revoke timestamp."""
        self.revoked_at = revoked_at or datetime.now(timezone.utc)
        self.status = TOKEN_STATUS_REVOKED

    def mark_used(self, *, used_at: datetime | None = None) -> None:
        """Stamp last usage time for active token accounting."""
        self.last_used_at = used_at or datetime.now(timezone.utc)


class TokenUsageStat(Base):
    """Aggregated usage counters for one bearer token."""

    __tablename__ = "token_usage_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bearer_token_id: Mapped[int] = mapped_column(
        ForeignKey("service_bearer_tokens.id"),
        nullable=False,
        unique=True,
    )
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expiry_notice_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    bearer_token: Mapped[ServiceBearerToken] = relationship(back_populates="usage_stats")


class TokenUsageLog(Base):
    """Detailed audit log of bearer-token lifecycle and usage events."""

    __tablename__ = "token_usage_logs"
    __table_args__ = (
        Index(
            "ix_token_usage_logs_event_type_event_at",
            "event_type",
            "event_at",
        ),
        Index(
            "ix_token_usage_logs_account_event_at",
            "account_id",
            "event_type",
            "event_at",
        ),
        CheckConstraint(
            "(bearer_token_id IS NOT NULL AND oauth_access_token_id IS NULL)"
            " OR (bearer_token_id IS NULL AND oauth_access_token_id IS NOT NULL)",
            name="ck_token_usage_logs_single_subject",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id"),
        nullable=False,
    )
    bearer_token_id: Mapped[int | None] = mapped_column(
        ForeignKey("service_bearer_tokens.id"),
        nullable=True,
    )
    oauth_access_token_id: Mapped[int | None] = mapped_column(
        ForeignKey("oauth_access_tokens.id"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    event_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    bearer_token: Mapped[ServiceBearerToken] = relationship(back_populates="usage_logs")


class OAuthClient(Base):
    """Dynamic OAuth public client registered by ChatGPT."""

    __tablename__ = "oauth_clients"
    __table_args__ = (
        UniqueConstraint("client_id", name="uq_oauth_clients_client_id"),
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in OAUTH_CLIENT_STATUSES)})",
            name="ck_oauth_clients_status",
        ),
        Index("ix_oauth_clients_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(96), nullable=False)
    client_name: Mapped[str | None] = mapped_column(String(240), nullable=True)
    redirect_uris_json: Mapped[str] = mapped_column(Text, nullable=False)
    token_endpoint_auth_method: Mapped[str] = mapped_column(String(32), nullable=False)
    grant_types_json: Mapped[str] = mapped_column(Text, nullable=False)
    response_types_json: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=OAUTH_STATUS_ACTIVE)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OAuthGrant(Base):
    """Authorized ChatGPT grant bound to one Vetmanager connection."""

    __tablename__ = "oauth_grants"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in OAUTH_GRANT_STATUSES)})",
            name="ck_oauth_grants_status",
        ),
        Index("ix_oauth_grants_account_status", "account_id", "status"),
        Index("ix_oauth_grants_connection_status", "vetmanager_connection_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False, index=True)
    vetmanager_connection_id: Mapped[int] = mapped_column(
        ForeignKey("vetmanager_connections.id"),
        nullable=False,
        index=True,
    )
    client_id: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    scopes_json: Mapped[str] = mapped_column(Text, nullable=False)
    access_preset: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_depersonalized: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=OAUTH_STATUS_ACTIVE)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)


class OAuthAuthorizationCode(Base):
    """Single-use OAuth authorization code stored as hash-at-rest."""

    __tablename__ = "oauth_authorization_codes"
    __table_args__ = (
        UniqueConstraint("code_hash", name="uq_oauth_authorization_codes_code_hash"),
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in OAUTH_CODE_STATUSES)})",
            name="ck_oauth_authorization_codes_status",
        ),
        Index("ix_oauth_authorization_codes_client_status", "client_id", "status"),
        Index("ix_oauth_authorization_codes_expires", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code_prefix: Mapped[str] = mapped_column(String(32), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    client_id: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    redirect_uri: Mapped[str] = mapped_column(Text, nullable=False)
    resource: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    access_preset: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_depersonalized: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    code_challenge: Mapped[str] = mapped_column(String(160), nullable=False)
    code_challenge_method: Mapped[str] = mapped_column(String(16), nullable=False)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False, index=True)
    vetmanager_connection_id: Mapped[int] = mapped_column(
        ForeignKey("vetmanager_connections.id"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=OAUTH_STATUS_ACTIVE)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class OAuthAccessToken(Base):
    """OAuth access token metadata; raw token is returned once and never stored."""

    __tablename__ = "oauth_access_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_oauth_access_tokens_token_hash"),
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in OAUTH_TOKEN_STATUSES)})",
            name="ck_oauth_access_tokens_status",
        ),
        Index("ix_oauth_access_tokens_grant_status", "grant_id", "status"),
        Index("ix_oauth_access_tokens_expires", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grant_id: Mapped[int] = mapped_column(ForeignKey("oauth_grants.id"), nullable=False, index=True)
    token_prefix: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    resource: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=OAUTH_STATUS_ACTIVE)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class OAuthRefreshToken(Base):
    """Rotating OAuth refresh token stored as hash-at-rest."""

    __tablename__ = "oauth_refresh_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_oauth_refresh_tokens_token_hash"),
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in OAUTH_TOKEN_STATUSES)})",
            name="ck_oauth_refresh_tokens_status",
        ),
        Index("ix_oauth_refresh_tokens_grant_status", "grant_id", "status"),
        Index("ix_oauth_refresh_tokens_expires", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grant_id: Mapped[int] = mapped_column(ForeignKey("oauth_grants.id"), nullable=False, index=True)
    token_prefix: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    resource: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=OAUTH_STATUS_ACTIVE)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_token_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class AgentFeedbackReport(Base):
    """Untrusted agent/user feedback stored after strict redaction."""

    __tablename__ = "agent_feedback_reports"
    __table_args__ = (
        UniqueConstraint("reply_row_key", name="uq_feedback_reply_row_key"),
        CheckConstraint(
            "(reply_origin IS NULL AND reply_origin_evidence IS NULL) OR "
            "(account_id IS NOT NULL AND reply_origin IS NOT NULL AND ("
            "(reply_origin IN ('web', 'bearer', 'oauth') AND reply_origin_evidence IS NULL) OR "
            "(reply_origin = 'reviewed_legacy' AND reply_origin_evidence IS NOT NULL)))",
            name="ck_feedback_reply_origin",
        ),
        CheckConstraint(
            f"source IN ({', '.join(repr(s) for s in FEEDBACK_SOURCES)})",
            name="ck_agent_feedback_reports_source",
        ),
        CheckConstraint(
            f"category IN ({', '.join(repr(s) for s in FEEDBACK_CATEGORIES)})",
            name="ck_agent_feedback_reports_category",
        ),
        CheckConstraint(
            f"severity IN ({', '.join(repr(s) for s in FEEDBACK_SEVERITIES)})",
            name="ck_agent_feedback_reports_severity",
        ),
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in FEEDBACK_STATUSES)})",
            name="ck_agent_feedback_reports_status",
        ),
        Index(
            "ix_agent_feedback_reports_tool_fingerprint",
            "related_tool",
            "error_fingerprint_hash",
        ),
        Index(
            "ix_agent_feedback_reports_status_created",
            "status",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=FEEDBACK_STATUS_NEW)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    bearer_token_id: Mapped[int | None] = mapped_column(
        ForeignKey("service_bearer_tokens.id"),
        nullable=True,
        index=True,
    )
    related_tool: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    related_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    params_shape_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str] = mapped_column(String(240), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_fix: Mapped[str | None] = mapped_column(Text, nullable=True)
    reproduce: Mapped[str | None] = mapped_column(Text, nullable=True)
    reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    reply_row_key: Mapped[str | None] = mapped_column(String(36), default=lambda: str(uuid4()))
    reply_origin: Mapped[str | None] = mapped_column(String(20))
    reply_origin_evidence: Mapped[str | None] = mapped_column(String(128))
    held_reply: Mapped[str | None] = mapped_column(Text)
    reply_sequence: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error_fingerprint_hash: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    known_issue_id: Mapped[int | None] = mapped_column(ForeignKey("known_issues.id"), nullable=True)
    duplicate_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("agent_feedback_reports.id"),
        nullable=True,
    )
    redaction_version: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="2")
    possible_pii: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_human_web_submission: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class AgentFeedbackReply(Base):
    """One approved operator result for a feedback report."""

    __tablename__ = "agent_feedback_replies"
    __table_args__ = (
        UniqueConstraint("feedback_id", "position", name="uq_feedback_reply_position"),
        UniqueConstraint("feedback_id", "phase", "result_version", name="uq_feedback_reply_result"),
        CheckConstraint("phase IN ('triage', 'release')", name="ck_feedback_reply_phase"),
    )

    operation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    feedback_id: Mapped[int] = mapped_column(ForeignKey("agent_feedback_reports.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(8))
    result_version: Mapped[str] = mapped_column(String(128))
    body: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(String(128))
    storage_epoch: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GuestFeedbackTicket(Base):
    """Private access proof and one operator reply for an ownerless feedback row."""

    __tablename__ = "guest_feedback_tickets"
    __table_args__ = (
        CheckConstraint("region = 'ru' AND topic IN ('login', 'connection')", name="ck_guest_feedback_topic"),
        CheckConstraint(
            "(reply IS NULL AND reply_operation IS NULL AND reply_epoch IS NULL AND reply_approval IS NULL) OR "
            "(reply IS NOT NULL AND reply_operation IS NOT NULL AND reply_epoch IS NOT NULL AND reply_approval IS NOT NULL)",
            name="ck_guest_feedback_reply",
        ),
        UniqueConstraint("intent_nonce", name="uq_guest_feedback_intent"),
        UniqueConstraint("reply_operation", name="uq_guest_feedback_operation"),
    )

    report_row_key: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_feedback_reports.reply_row_key", ondelete="CASCADE"), primary_key=True,
    )
    region: Mapped[str] = mapped_column(String(2))
    topic: Mapped[str] = mapped_column(String(16))
    intent_nonce: Mapped[str] = mapped_column(String(64))
    payload_mac: Mapped[str] = mapped_column(String(64))
    secret_verifier: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    reply: Mapped[str | None] = mapped_column(Text)
    reply_operation: Mapped[str | None] = mapped_column(String(36))
    reply_epoch: Mapped[str | None] = mapped_column(String(36))
    reply_approval: Mapped[str | None] = mapped_column(String(64))


class ReportAiJobRating(Base):
    """Original sanitized Report AI intent and optional agent rating."""

    __tablename__ = "report_ai_job_ratings"
    __table_args__ = (
        UniqueConstraint("account_id", "connection_id", "domain", "job_id",
                         name="uq_report_ai_job_ratings_owner_job"),
        CheckConstraint("score IS NULL OR score BETWEEN 1 AND 10",
                        name="ck_report_ai_job_ratings_score"),
        Index("ix_report_ai_job_ratings_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    connection_id: Mapped[int] = mapped_column(Integer, nullable=False)
    domain: Mapped[str] = mapped_column(String(128), nullable=False)
    job_id: Mapped[int] = mapped_column(Integer, nullable=False)
    intent_text: Mapped[str] = mapped_column(Text, nullable=False)
    intent_from_create: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"))
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now())
    rated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KnownIssue(Base):
    """Operator-verified issue that may expose a deterministic agent playbook."""

    __tablename__ = "known_issues"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in KNOWN_ISSUE_STATUSES)})",
            name="ck_known_issues_status",
        ),
        CheckConstraint(
            f"category IN ({', '.join(repr(s) for s in FEEDBACK_CATEGORIES)})",
            name="ck_known_issues_category",
        ),
        CheckConstraint(
            f"severity IN ({', '.join(repr(s) for s in FEEDBACK_SEVERITIES)})",
            name="ck_known_issues_severity",
        ),
        Index(
            "ix_known_issues_tool_fingerprint",
            "related_tool",
            "error_fingerprint_hash",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    related_tool: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    error_fingerprint_hash: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    match_rules_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_playbook_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    public_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    workaround: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    fixed_in_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    report_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KnownIssueNoMatchTrace(Base):
    """Bounded, sanitized evidence for failure lookups without a known issue."""

    __tablename__ = "known_issue_no_match_traces"
    __table_args__ = (
        Index("ix_known_issue_no_match_traces_tool_created", "related_tool", "created_at"),
        Index("ix_known_issue_no_match_traces_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    related_tool: Mapped[str] = mapped_column(String(128), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    normalized_error_text: Mapped[str] = mapped_column(Text, nullable=False)
    possible_pii: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


KNOWN_ISSUE_MATCH_SOURCES = ("injection", "report", "auto")


class KnownIssueMatchEvent(Base):
    """Privacy-safe analytics row: one per known-issue match (no raw payload)."""

    __tablename__ = "known_issue_match_events"
    __table_args__ = (
        CheckConstraint(
            "source IN ('injection', 'report', 'auto')",
            name="ck_known_issue_match_events_source",
        ),
        Index(
            "ix_known_issue_match_events_known_issue_created",
            "known_issue_id",
            "created_at",
        ),
        Index(
            "ix_known_issue_match_events_account_created",
            "account_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    known_issue_id: Mapped[int] = mapped_column(
        ForeignKey("known_issues.id", ondelete="CASCADE"),
        nullable=False,
    )
    related_tool: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_fingerprint_hash: Mapped[str | None] = mapped_column(String(96), nullable=True)
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"),
        nullable=True,
    )
    bearer_token_id: Mapped[int | None] = mapped_column(
        ForeignKey("service_bearer_tokens.id", ondelete="SET NULL"),
        nullable=True,
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
