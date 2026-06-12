import secrets
import uuid
from database import SessionLocal, engine
from models import Base, AnonymousUser, Complaint, User
from security import hash_token

# Recreate tables if they don't exist
Base.metadata.create_all(bind=engine)

def seed_data():
    db = SessionLocal()
    try:
        # 1. Create the Admin (in 'users' table)
        admin_raw_token = secrets.token_hex(32)
        admin = User(
            token=admin_raw_token, 
            is_admin=True
        )
        db.add(admin)

        # 2. Create a Mock Anonymous User
        user_raw_token = secrets.token_hex(32)
        anon_user = AnonymousUser(
            token_hash=hash_token(user_raw_token)
        )
        db.add(anon_user)
        db.commit()
        db.refresh(anon_user)

        # 3. Create Mock Complaints (Updated with attachment_url support)
        mock_complaints = [
            ("Slow Connection", "The onion site takes too long to respond."),
            ("Multimedia Test", "Verifying if the new image upload feature is working."),
            ("Spam report", "I am seeing the same complaint over and over."),
            ("Great Service", "Thank you for providing a secure way to talk."),
            ("Bug Report", "The captcha sometimes fails even with the right answer.")
        ]

        for title, desc in mock_complaints:
            new_complaint = Complaint(
                user_id=anon_user.id,
                title=title,
                description=desc,
                status="submitted",
                attachment_url=None  # Explicitly setting this for seeded data
            )
            db.add(new_complaint)
        
        db.commit()

        print("--- DATABASE SEEDED ---")
        print(f"ADMIN TOKEN (Use for /admin-panel): {admin_raw_token}")
        print(f"USER TOKEN (To view 'My Complaints'): {user_raw_token}")
        print("-----------------------")

    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    seed_data()