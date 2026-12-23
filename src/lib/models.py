import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import Enum, ForeignKey, String, TypeDecorator
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    declared_attr,
    mapped_column,
    relationship,
)

from lib.enums import TransactionType


class UserRole(str, enum.Enum):
    USER = "user"
    ADMIN = "admin"


class Timestamp(TypeDecorator):
    """Stores UTC timestamps as ISO 8601 text with milliseconds, such as `2026-12-20T10:27:21.000Z`."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        text = value.astimezone(UTC).isoformat(timespec="milliseconds")
        return text.replace("+00:00", "Z")

    def process_result_value(self, value: str | None, dialect) -> datetime | None:
        return None if value is None else datetime.fromisoformat(value)


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    @declared_attr.directive
    def __table_args__(cls) -> dict[str, bool]:
        # D1 writes run in a batch at commit, so nothing reads generated values back.
        return {"implicit_returning": False}

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=now)
    # A new row starts with `updated_at` equal to `created_at`, which SQLAlchemy fills first.
    updated_at: Mapped[datetime] = mapped_column(
        Timestamp,
        default=lambda context: context.get_current_parameters()["created_at"],
        onupdate=now,
    )

    def to_dict(self):
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class User(Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(unique=True)
    password: Mapped[str]
    name: Mapped[str]
    points: Mapped[int] = mapped_column(default=0)
    bio: Mapped[str | None]
    birthday: Mapped[str | None]  # TODO: Use datetime
    # The old password reset answer. Reset links replaced it and nothing reads it.
    security: Mapped[str | None]
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.USER)
    # When the user last proved they own `email`, with Google sign-in or a password reset link.
    email_verified_at: Mapped[datetime | None] = mapped_column(Timestamp)

    followings: Mapped[list["UserFollow"]] = relationship(
        back_populates="user", foreign_keys="UserFollow.user_id"
    )
    followers: Mapped[list["UserFollow"]] = relationship(
        back_populates="follower", foreign_keys="UserFollow.follower_id"
    )


class UserFollow(Base):
    __tablename__ = "user_follows"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    follower_id: Mapped[str] = mapped_column(ForeignKey("users.id"))

    user = relationship("User", foreign_keys=[user_id], back_populates="followings")
    follower = relationship(
        "User", foreign_keys=[follower_id], back_populates="followers"
    )


class Event(Base):
    __tablename__ = "events"

    title: Mapped[str]
    description: Mapped[str | None]
    location: Mapped[str]
    date: Mapped[str]
    image_url: Mapped[str | None]

    attendees: Mapped[list["EventAttendee"]] = relationship(
        back_populates="event", cascade="all, delete"
    )


class EventAttendee(Base):
    __tablename__ = "event_attendees"

    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))

    event: Mapped["Event"] = relationship(back_populates="attendees")
    user: Mapped["User"] = relationship()


class Post(Base):
    __tablename__ = "posts"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str]
    image_url: Mapped[str | None]

    user: Mapped["User"] = relationship()
    likes: Mapped[list["PostLike"]] = relationship(
        back_populates="post", cascade="all, delete"
    )
    messages: Mapped[list["PostComment"]] = relationship(
        back_populates="post", cascade="all, delete"
    )
    saves: Mapped[list["PostSaved"]] = relationship(
        back_populates="post", cascade="all, delete"
    )
    shares: Mapped[int] = mapped_column(default=0)


class PostLike(Base):
    __tablename__ = "post_likes"

    post_id: Mapped[str] = mapped_column(ForeignKey("posts.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))

    post: Mapped["Post"] = relationship(back_populates="likes")
    user: Mapped["User"] = relationship()


class PostComment(Base):
    __tablename__ = "post_comments"

    message: Mapped[str]

    post_id: Mapped[str] = mapped_column(ForeignKey("posts.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))

    post: Mapped["Post"] = relationship(back_populates="messages")
    user: Mapped["User"] = relationship()


class PostSaved(Base):
    __tablename__ = "post_save"

    post_id: Mapped[str] = mapped_column(ForeignKey("posts.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))

    post: Mapped["Post"] = relationship(back_populates="saves")
    user: Mapped["User"] = relationship()


class Task(Base):
    __tablename__ = "tasks"

    name: Mapped[str]
    description: Mapped[str]
    points: Mapped[int]
    criteria: Mapped[str]
    image_url: Mapped[str | None]

    players: Mapped[list["TaskStatus"]] = relationship(
        back_populates="task", cascade="all, delete"
    )


class TaskStatus(Base):
    __tablename__ = "task_status"

    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    completed: Mapped[bool] = mapped_column(default=False)
    attempts: Mapped[int] = mapped_column(default=0)

    task: Mapped["Task"] = relationship()
    user: Mapped["User"] = relationship()


class Product(Base):
    __tablename__ = "products"

    name: Mapped[str]
    description: Mapped[str | None]
    points: Mapped[int] = mapped_column(default=0)
    stock: Mapped[int] = mapped_column(default=0)
    image_url: Mapped[str | None]


class Transaction(Base):
    __tablename__ = "transactions"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    type: Mapped[TransactionType] = mapped_column(Enum(TransactionType))
    amount: Mapped[int]
    description: Mapped[str | None]

    user: Mapped[User] = relationship()


class Message(Base):
    __tablename__ = "messages"

    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    receiver_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    message: Mapped[str]
    is_visible: Mapped[bool] = mapped_column(default=True)

    sender: Mapped["User"] = relationship(foreign_keys=[sender_id])
    receiver: Mapped["User"] = relationship(foreign_keys=[receiver_id])

    def to_dict(self):
        return super().to_dict() | {
            "sender_id": self.sender_id,
            "receiver_id": self.receiver_id,
            "message": self.message,
            "is_visible": self.is_visible,
        }


class Rooms(Base):
    """Nothing reads or writes this table. It stays because dropping it would need a migration."""

    __tablename__ = "rooms"

    user_1: Mapped[str] = mapped_column(ForeignKey("users.id"))
    user_2: Mapped[str] = mapped_column(ForeignKey("users.id"))
