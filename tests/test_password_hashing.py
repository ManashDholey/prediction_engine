from werkzeug.security import generate_password_hash

from platform_core.security import hash_password, verify_password


def test_new_passwords_use_argon2_and_verify():
    encoded = hash_password('synthetic-password-value')

    assert encoded.startswith('$argon2id$')
    assert verify_password(encoded, 'synthetic-password-value')
    assert not verify_password(encoded, 'different-password')


def test_legacy_werkzeug_hashes_remain_verifiable_for_login_upgrade():
    encoded = generate_password_hash('legacy-synthetic-password')

    assert verify_password(encoded, 'legacy-synthetic-password')
    assert not verify_password(encoded, 'incorrect-password')
