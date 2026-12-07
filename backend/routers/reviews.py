from typing import Annotated
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from backend.db.models import Review
from backend.db.database import  SessionLocal
from starlette import status

router = APIRouter()