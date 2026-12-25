import os
import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.bootstrap import seed_achievements_if_needed


DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://giftgoblin@localhost:5432/giftgoblin")


def main() -> None:
    engine = create_engine(DATABASE_URL)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_local()

    try:
        created = seed_achievements_if_needed(db)
        if created:
            print(f"Seeded {created} achievements.")
        else:
            print("Achievements already seeded.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
