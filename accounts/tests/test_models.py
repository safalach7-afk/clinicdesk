import pytest
from django.db import IntegrityError, transaction

from accounts.models import User
from accounts.tests.factories import DEFAULT_PASSWORD, UserFactory

pytestmark = pytest.mark.django_db


def test_password_is_hashed():
    user = User.objects.create_user(email="asha@example.com", password="StrongPass123!")

    assert user.password != "StrongPass123!"
    assert user.check_password("StrongPass123!")


def test_email_is_normalised():
    user = User.objects.create_user(email="  Asha@Example.COM  ", password="StrongPass123!")

    assert user.email == "asha@example.com"


@pytest.mark.parametrize("bad_email", ["", "   ", None])
def test_empty_email_fails(bad_email):
    with pytest.raises(ValueError):
        User.objects.create_user(email=bad_email, password="StrongPass123!")


def test_normal_user_is_not_staff():
    user = User.objects.create_user(email="asha@example.com", password="StrongPass123!")

    assert user.is_staff is False
    assert user.is_superuser is False


def test_superuser_flags():
    admin = User.objects.create_superuser(email="boss@example.com", password="StrongPass123!")

    assert admin.is_staff is True
    assert admin.is_superuser is True


def test_superuser_with_is_staff_false_is_refused():
    with pytest.raises(ValueError):
        User.objects.create_superuser(
            email="boss@example.com", password="StrongPass123!", is_staff=False
        )


def test_factory_creates_unique_emails_and_usable_password():
    first, second = UserFactory.create_batch(2)

    assert first.email != second.email
    assert first.check_password(DEFAULT_PASSWORD)


def test_database_refuses_emails_that_differ_only_in_case():
    UserFactory(email="asha@example.com")

    # Bypass the manager (it would lower-case the email) so the database does the check.
    with pytest.raises(IntegrityError), transaction.atomic():
        User(email="Asha@Example.com").save()


def test_first_and_last_name_fields_are_removed():
    field_names = {field.name for field in User._meta.get_fields()}

    assert "first_name" not in field_names
    assert "last_name" not in field_names


def test_full_name_is_saved_and_used():
    user = UserFactory(full_name="Asha Sharma")
    user.refresh_from_db()

    assert user.full_name == "Asha Sharma"
    assert user.get_full_name() == "Asha Sharma"
