from datetime import datetime
from typing import Literal
import re
from pydantic import BaseModel, Field, model_validator, field_validator
from backend.schemas.users import InputModel


class ReadingPosition(InputModel):
    file_revision: str = Field(pattern=r'^[a-f0-9]{64}$')
    format: Literal['PDF', 'EPUB']
    page: int | None = Field(default=None, ge=1, le=10000)
    total_pages: int | None = Field(default=None, ge=1, le=10000)
    cfi: str | None = Field(default=None, max_length=2000)
    percent: float = Field(ge=0, le=100, allow_inf_nan=False)

    @model_validator(mode='after')
    def validate_position(self):
        if self.format == 'PDF':
            if self.page is None or self.total_pages is None or self.page > self.total_pages or self.cfi is not None:
                raise ValueError('Для PDF потрібна коректна сторінка та кількість сторінок.')
        elif self.page is not None or self.total_pages is not None or not self.cfi or not re.fullmatch(r'epubcfi\(/[^\x00-\x1f<>]{1,1988}\)', self.cfi):
            raise ValueError('Позиція EPUB повинна бути коректним EPUB CFI.')
        return self

    def locator(self):
        return {'page': self.page, 'total_pages': self.total_pages} if self.format == 'PDF' else {'cfi': self.cfi}


class BookmarkCreate(ReadingPosition):
    label: str = Field(min_length=1, max_length=100)

    @field_validator('label')
    @classmethod
    def trim_label(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('Вкажіть назву закладки.')
        return value


class SavedProgress(BaseModel):
    format: str
    position: dict
    percent: float
    updated_at: datetime


class BookmarkResponse(BaseModel):
    id: int
    label: str
    format: str
    position: dict
    created_at: datetime | None


class ReadingState(BaseModel):
    file_revision: str
    progress: SavedProgress | None
    bookmarks: list[BookmarkResponse]
    stale: bool
