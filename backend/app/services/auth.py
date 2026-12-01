import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.concurrency import run_in_threadpool

from app.core.security import DUMMY_HASH, verify_and_update, verify_password
from app.models.user import Role, User


def _user_with_access():
    # Async can't lazy-load, so roles -> permissions and discipline are loaded up front.
    return select(User).options(
        selectinload(User.roles).selectinload(Role.permissions),
        selectinload(User.discipline),
    )


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(_user_with_access().where(User.email == email.strip().lower()))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    result = await db.execute(_user_with_access().where(User.id == user_id))
    return result.scalar_one_or_none()


def is_usable(user: User) -> bool:
    return user.is_active and user.deleted_at is None and user.archived_at is None and user.purged_at is None


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    user = await get_user_by_email(db, email)
    # Hashing is CPU work. Run it off the event loop so other people's requests keep moving.
    if user is None:
        await run_in_threadpool(verify_password, password, DUMMY_HASH)  # equalize timing
        return None
    ok, updated = await run_in_threadpool(verify_and_update, password, user.hashed_password)
    if not ok or not is_usable(user):
        return None
    if updated:
        user.hashed_password = updated  # saved with the sign-in's commit
    return user


def permission_codes(user: User) -> set[str]:
    return {perm.code for role in user.roles for perm in role.permissions}
