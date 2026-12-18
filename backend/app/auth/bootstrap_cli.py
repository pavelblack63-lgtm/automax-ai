"""Interactive one-time command: python -m app.auth.bootstrap_cli."""
from getpass import getpass

from app.auth.bootstrap import bootstrap_owner
from app.core.database import SessionLocal


def main() -> None:
    organization = input("Organization name: ").strip()
    branch = input("First branch name: ").strip()
    email = input("Owner email: ").strip()
    password = getpass("Owner password (minimum 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match")

    session = SessionLocal()
    try:
        org, first_branch, owner = bootstrap_owner(
            session,
            organization_name=organization,
            branch_name=branch,
            email=email,
            password=password,
        )
        print(f"Created organization #{org.id}, branch #{first_branch.id}, owner {owner.email}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
