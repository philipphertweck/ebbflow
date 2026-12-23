"""Forgotten password: python -m ebbflow.reset_password."""

from sqlalchemy import delete

from ebbflow.db import get_sessionmaker
from ebbflow.models.auth import AppPassword, LoginSession


def main() -> None:
    with get_sessionmaker()() as session:
        session.execute(delete(AppPassword))
        session.execute(delete(LoginSession))
        session.commit()
    print("Password removed and all sessions ended. Set a new one on your next visit.")


if __name__ == "__main__":
    main()
