"""The profile: in R0 only the time zone and units every date needs (D8, TDD 5.1)."""

from typing import Literal

from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned

Units = Literal["metric", "us"]


class Profile(UserOwned, Base):
    """One live profile per User, created by the first sign-in that finds none."""

    __tablename__ = "profiles"

    time_zone: Mapped[str] = mapped_column(Text)
    units: Mapped[Units] = mapped_column(Text)
