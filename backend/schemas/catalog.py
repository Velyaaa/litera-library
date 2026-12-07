from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from backend.schemas.users import InputModel


class BookCreate(InputModel):
    title: str = Field(min_length=1, max_length=255)
    author: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=50)
    description: str = Field(default='', max_length=10000)
    publication_year: int | None = Field(default=None, ge=1, le=2100)

    @field_validator('title', 'author', 'category')
    @classmethod
    def trim_required(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('Поле не може бути порожнім.')
        return value


class BookUpdate(InputModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    author: str | None = Field(default=None, min_length=1, max_length=100)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=10000)
    publication_year: int | None = Field(default=None, ge=1, le=2100)
    is_public: bool | None = None

    @field_validator('title', 'author', 'category')
    @classmethod
    def trim_required(cls, value):
        if value is None or not value.strip():
            raise ValueError('Поле не може бути порожнім.')
        return value.strip()

    @model_validator(mode='after')
    def reject_null_visibility(self):
        if 'is_public' in self.model_fields_set and self.is_public is None:
            raise ValueError('Видимість має бути true або false.')
        if 'description' in self.model_fields_set and self.description is None:
            raise ValueError('Опис має бути текстом.')
        return self


class BookResponse(BaseModel):
    id: int
    title: str
    author: str | None
    category: str | None
    description: str | None
    publication_year: int | None
    average_rating: float | None
    is_public: bool
    cover_url: str | None
    file_url: str | None
    file_format: str | None
    version: str
    file_revision: str | None


class BookPage(BaseModel):
    items: list[BookResponse]
    total: int
    page: int
    page_size: int


class PublicReview(BaseModel):
    id: int
    author: str
    rating_value: float
    comment_text: str | None
    created_at: datetime | None


class ReviewPage(BaseModel):
    items: list[PublicReview]
    total: int
    page: int
    page_size: int


class BlockRequest(InputModel):
    is_blocked: bool


class ModerateRequest(InputModel):
    is_approved: bool
