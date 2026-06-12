import uuid
from sqlalchemy import Column, String, Text, ForeignKey, DateTime, Integer, Boolean
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from database import Base

class AnonymousUser(Base):
    __tablename__ = "anonymous_users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    token_hash = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Complaint(Base):
    __tablename__ = "complaints"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("anonymous_users.id"))
    title = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    
    # Stores the first uploaded file for backward compatibility
    attachment_url = Column(String, nullable=True)
    # Stores all uploaded files as a JSON string
    attachments_json = Column(Text, nullable=True)
    
    status = Column(String, default="submitted")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ComplaintMessage(Base):
    __tablename__ = "complaint_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    complaint_id = Column(UUID(as_uuid=True), ForeignKey("complaints.id"), nullable=False)
    sender_role = Column(String, nullable=False)  # "admin" or "user"
    message = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String, unique=True, index=True)
    is_admin = Column(Boolean, default=False)