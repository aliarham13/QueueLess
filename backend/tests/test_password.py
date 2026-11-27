from app.services.password import hash_password, verify_password


def test_password_is_hashed():
    password = "QueueLess@Secure123"

    hashed_password = hash_password(password)

    assert hashed_password != password
    assert hashed_password.startswith("$argon2id$")


def test_correct_password_is_verified():
    password = "QueueLess@Secure123"

    hashed_password = hash_password(password)

    assert verify_password(password, hashed_password) is True


def test_incorrect_password_is_rejected():
    hashed_password = hash_password("QueueLess@Secure123")

    assert verify_password("WrongPassword123", hashed_password) is False