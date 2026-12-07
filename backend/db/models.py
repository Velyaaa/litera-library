from sqlalchemy import Column, Integer, String, Float, Boolean, Text, DateTime, ForeignKey, UnicodeText, Unicode
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from backend.db.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(Unicode(50), nullable=False, index=True)
    email = Column(String(100), nullable=False, index=True, unique=True)
    hashed_password = Column(String(255), nullable=False)
    role = Column(Unicode(25), nullable=False)
    is_blocked = Column(Boolean, default=False)

    reviews = relationship("Review", back_populates="user")
    favorites = relationship("Favorite", back_populates="user")
    bookmarks = relationship("ReadingBookmark", back_populates="user")
    password_reset_token = relationship("PasswordResetToken", back_populates="user")

class Book(Base):
    __tablename__ = "books"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(Unicode(255), nullable=False, index=True)
    author = Column(Unicode(100), index=True)
    category = Column(Unicode(50), index=True)
    description = Column(UnicodeText)
    publication_year = Column(Integer)
    average_rating = Column(Float, index=True)
    cover_url = Column(String(500), nullable=True)
    file_url = Column(String(500), nullable=True)
    is_public = Column(Boolean, default=True)

    reviews = relationship("Review", back_populates="book")
    favorites = relationship("Favorite", back_populates="book")
    bookmarks = relationship("ReadingBookmark", back_populates="book")


class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    book_id = Column(Integer, ForeignKey("books.id", ondelete="CASCADE"), index=True)
    rating_value = Column(Float, nullable=False)
    comment_text = Column(Unicode(1000), nullable=True, default=None)
    created_at = Column(DateTime, index=True, default=func.now())
    is_approved = Column(Boolean, default=False)

    user = relationship("User", back_populates="reviews")
    book = relationship("Book", back_populates="reviews")

class Favorite(Base):
    __tablename__ = "favorites"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    book_id = Column(Integer, ForeignKey("books.id", ondelete="CASCADE"), primary_key=True)

    user = relationship("User", back_populates="favorites")
    book = relationship("Book", back_populates="favorites")

class ReadingBookmark(Base):
    __tablename__ = "reading_bookmarks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    book_id = Column(Integer, ForeignKey("books.id", ondelete="CASCADE"), index=True)
    locator_data = Column(UnicodeText)
    label = Column(Unicode(100), nullable=True)
    file_revision = Column(String(64), nullable=True)
    format = Column(String(4), nullable=True)
    created_at = Column(DateTime, default=func.now())

    user = relationship("User", back_populates="bookmarks")
    book = relationship("Book", back_populates="bookmarks")


class ReadingProgress(Base):
    __tablename__ = 'reading_progress'
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    book_id = Column(Integer, ForeignKey('books.id', ondelete='CASCADE'), primary_key=True)
    file_revision = Column(String(64), nullable=False)
    format = Column(String(4), nullable=False)
    locator_data = Column(UnicodeText, nullable=False)
    percent = Column(Float, nullable=False, default=0)
    updated_at = Column(DateTime, nullable=False, default=func.now())

class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    token = Column(String(255), primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at = Column(DateTime)

    user = relationship("User", back_populates="password_reset_token")


class AuthSession(Base):
    """Server-side sessions allow immediate logout and password-change revocation."""
    __tablename__ = "auth_sessions"
    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)


class BrowserSession(Base):
    __tablename__ = 'browser_sessions'
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    password_version = Column(String(64), nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)


class StorageCleanup(Base):
    """Durable deletion queue: SQL changes succeed even if MinIO is briefly unavailable."""
    __tablename__ = 'storage_cleanup'
    object_key = Column(String(500), primary_key=True)


class AdminAudit(Base):
    """Administrative changes, written in the same transaction as the change."""
    __tablename__ = 'admin_audit'
    id = Column(Integer, primary_key=True)
    actor = Column(Unicode(100), nullable=False)
    action = Column(Unicode(50), nullable=False)
    entity = Column(Unicode(30), nullable=False)
    entity_id = Column(Integer, nullable=False)
    summary = Column(Unicode(500), nullable=False)
    created_at = Column(DateTime, nullable=False, default=func.now())
