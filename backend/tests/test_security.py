from datetime import timedelta

from app.core.security import create_access_token, decode_access_token, hash_password, verify_password


def test_password_hash_roundtrip():
    hashed = hash_password("correct horse")
    assert hashed != "correct horse"
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong", hashed)


def test_token_roundtrip():
    token = create_access_token("abc-123")
    assert decode_access_token(token) == "abc-123"


def test_expired_token_rejected():
    token = create_access_token("abc-123", expires_delta=timedelta(seconds=-1))
    assert decode_access_token(token) is None


def test_garbage_token_rejected():
    assert decode_access_token("not-a-token") is None


def test_new_hashes_use_the_lighter_argon2_setting():
    assert "$m=19456,t=2,p=1$" in hash_password("correct horse")


async def test_sign_in_upgrades_a_hash_made_with_older_settings(client, db_session):
    from pwdlib import PasswordHash
    from sqlalchemy import select

    from app.models.user import User

    student = await db_session.scalar(select(User).where(User.email == "daniel.reyes@miners.utep.edu"))
    old_hash = PasswordHash.recommended().hash("practicum-demo")
    assert "$m=65536,t=3,p=4$" in old_hash
    student.hashed_password = old_hash
    await db_session.flush()

    response = await client.post(
        "/api/v1/auth/login", data={"username": student.email, "password": "practicum-demo"}
    )
    assert response.status_code == 200, response.text
    await db_session.refresh(student)
    assert "$m=19456,t=2,p=1$" in student.hashed_password
    assert verify_password("practicum-demo", student.hashed_password)

    # A wrong password against an old hash is still refused and changes nothing.
    student.hashed_password = old_hash
    await db_session.flush()
    bad = await client.post("/api/v1/auth/login", data={"username": student.email, "password": "nope"})
    assert bad.status_code == 401
    await db_session.refresh(student)
    assert student.hashed_password == old_hash
