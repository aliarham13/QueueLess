from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.business import Business


class BusinessAlreadyExistsError(Exception):
    pass


class InvalidBusinessDataError(ValueError):
    pass


def create_business(
    db: Session,
    owner_id: UUID,
    business_data: dict,
) -> Business:

    name = business_data["name"].strip()
    category = business_data["category"].strip()

    if not name:
        raise InvalidBusinessDataError(
            "Business name cannot be empty."
        )

    if not category:
        raise InvalidBusinessDataError(
            "Business category cannot be empty."
        )

    existing_business = db.scalar(
        select(Business).where(
            Business.owner_id == owner_id
        )
    )

    if existing_business is not None:
        raise BusinessAlreadyExistsError(
            "You already have a registered business."
        )

    business = Business(
        owner_id=owner_id,
        name=name,
        category=category,
        description=business_data.get("description"),
        contact_email=business_data.get("contact_email"),
        contact_phone=business_data.get("contact_phone"),
        address=business_data.get("address"),
        is_active=True,
    )

    try:
        db.add(business)
        db.commit()
        db.refresh(business)

        return business

    except IntegrityError as error:
        db.rollback()

        diagnostic = getattr(error.orig, "diag", None)
        constraint_name = getattr(
            diagnostic,
            "constraint_name",
            None,
        )

        if constraint_name == "businesses_owner_id_key":
            raise BusinessAlreadyExistsError(
                "You already have a registered business."
            ) from error

        raise

    except Exception:
        db.rollback()
        raise


def get_business_by_owner(
    db: Session,
    owner_id: UUID,
) -> Business | None:

    return db.scalar(
        select(Business).where(
            Business.owner_id == owner_id
        )
    )


def update_business(
    db: Session,
    business: Business,
    business_data: dict,
) -> Business:

    if not business_data:
        raise InvalidBusinessDataError(
            "At least one field must be provided."
        )

    try:
        for field, value in business_data.items():

            if field in ("name", "category"):
                if value is None:
                    raise InvalidBusinessDataError(
                        f"{field.replace('_', ' ').capitalize()} cannot be empty."
                    )

                value = value.strip()

                if not value:
                    raise InvalidBusinessDataError(
                        f"{field.replace('_', ' ').capitalize()} cannot be empty."
                    )

            elif isinstance(value, str):
                value = value.strip()

                if not value and field in (
                    "description",
                    "contact_phone",
                    "address",
                ):
                    value = None

                elif not value and field == "contact_email":
                    value = None

                elif field == "contact_email":
                    value = value.lower()

            setattr(business, field, value)

        db.commit()
        db.refresh(business)

        return business

    except Exception:
        db.rollback()
        raise