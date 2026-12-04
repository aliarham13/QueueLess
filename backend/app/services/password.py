import unicodedata

from pwdlib import PasswordHash


password_hash = PasswordHash.recommended()


class PasswordPolicyError(ValueError):
    pass


def validate_password(password: str) -> None:
    if len(password) < 8:
        raise PasswordPolicyError(
            "Password must contain at least 8 characters."
        )

    if len(password) > 128:
        raise PasswordPolicyError(
            "Password must not exceed 128 characters."
        )

    if not any(character in "0123456789" for character in password):
        raise PasswordPolicyError(
            "Password must contain at least one numeric digit."
        )

    has_special_character = any(
        unicodedata.category(character)[0] in {"P", "S"}
        for character in password
    )

    if not has_special_character:
        raise PasswordPolicyError(
            "Password must contain at least one special character."
        )


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(
    password: str,
    hashed_password: str,
) -> bool:
    return password_hash.verify(password, hashed_password)