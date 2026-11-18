"""Schémas Pydantic : validation stricte de tout ce qui vient du client."""

from __future__ import annotations

import time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

# Bornes de plausibilité des horodatages client (ms).
MIN_CLIENT_TS_MS = 1_704_067_200_000  # 2024-01-01T00:00:00Z
MAX_FUTURE_SKEW_MS = 24 * 3600 * 1000  # 24 h d'avance tolérée

Category = Literal["depotoir_sauvage", "bac_plein", "caniveau_bouche", "autre"]
Volume = Literal["faible", "moyen", "important"]
PositionSource = Literal["gps", "manual", "none"]
PositionStatus = Literal["ok", "imprecise", "a_corriger"]


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        allow_inf_nan=False,
        str_strip_whitespace=True,
    )


def _check_ts(value: int | None, name: str) -> int | None:
    if value is None:
        return None
    now_ms = int(time.time() * 1000)
    if value < MIN_CLIENT_TS_MS:
        raise ValueError(f"{name} invalide : date antérieure au 01/01/2024 (horloge de l'appareil ?)")
    if value > now_ms + MAX_FUTURE_SKEW_MS:
        raise ValueError(f"{name} invalide : date dans le futur (horloge de l'appareil ?)")
    return value


class ReportIn(CamelModel):
    id: UUID
    schema_version: Literal[1]
    # Toléré mais jamais utilisé : l'identité vient du jeton. S'il diffère du jeton -> 403.
    agent_id: str | None = Field(default=None, max_length=64)
    agent_name: str | None = Field(default=None, max_length=120)
    device_id: UUID
    created_at: int = Field(description="ms epoch, horloge de l'appareil")
    category: Category
    volume_estimate: Volume
    note: str | None = Field(default=None, max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=100_000)
    position_timestamp: int | None = None
    position_source: PositionSource
    position_status: PositionStatus
    photo_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @field_validator("created_at")
    @classmethod
    def _created_at(cls, v: int) -> int:
        return _check_ts(v, "createdAt")  # type: ignore[return-value]

    @field_validator("position_timestamp")
    @classmethod
    def _pos_ts(cls, v: int | None) -> int | None:
        return _check_ts(v, "positionTimestamp")

    @field_validator("note")
    @classmethod
    def _note(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if any(ord(c) < 32 and c not in "\n\t" for c in v):
            raise ValueError("note : caractères de contrôle interdits")
        return v or None

    @model_validator(mode="after")
    def _position_consistency(self) -> "ReportIn":
        has_lat, has_lon = self.lat is not None, self.lon is not None
        if has_lat != has_lon:
            raise ValueError("lat et lon doivent être fournis ensemble")
        if self.position_source == "none":
            if has_lat or self.accuracy_m is not None:
                raise ValueError("positionSource 'none' : lat, lon et accuracyM doivent être nuls")
            if self.position_status != "a_corriger":
                raise ValueError("positionSource 'none' : positionStatus doit être 'a_corriger'")
        else:
            if not has_lat:
                raise ValueError(f"positionSource '{self.position_source}' : lat et lon sont obligatoires")
            if self.position_source == "gps" and (self.accuracy_m is None or self.position_timestamp is None):
                raise ValueError("positionSource 'gps' : accuracyM et positionTimestamp sont obligatoires")
        return self


class LoginIn(CamelModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)
    device_id: UUID


class RefreshIn(CamelModel):
    refresh_token: str = Field(min_length=20, max_length=200)
    device_id: UUID
