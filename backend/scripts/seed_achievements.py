import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.bootstrap import seed_achievements_if_needed

DATABASE_URL = os.environ.get('DATABASE_URL', 'postgresql://giftgoblin@localhost:5432/giftgoblin')

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
def seed_achievements():
    db = SessionLocal()

    try:
        created = seed_achievements_if_needed(db)
        if created:
            print(f"Successfully seeded {created} achievements!")
        else:
            print("Found existing achievements. Skipping seed.")
    except Exception as e:
        db.rollback()
        print(f"Error seeding achievements: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_achievements()
