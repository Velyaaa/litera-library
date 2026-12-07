from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class InputModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class EmailInput(InputModel):
    email: EmailStr = Field(max_length=100)

    @field_validator('email')
    @classmethod
    def normalize_email(cls, value):
        return str(value).lower()


class ProfileUpdate(InputModel):
    full_name: str = Field(min_length=3, max_length=50)

    @field_validator('full_name')
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if len(value) < 3:
            raise ValueError('Ім’я повинно містити щонайменше 3 символи.')
        return value


class NewPassword(InputModel):
    password: str = Field(min_length=8, max_length=128)

    @field_validator('password')
    @classmethod
    def strong_password(cls, value):
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError('Пароль повинен містити літери та цифри.')
        return value


class UserCreate(EmailInput, ProfileUpdate, NewPassword):
    pass


class LoginRequest(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class BrowserLoginRequest(LoginRequest):
    remember: bool = False


class PasswordChange(NewPassword):
    current_password: str = Field(min_length=1, max_length=128)


class PasswordReset(NewPassword):
    token: str = Field(min_length=32, max_length=256)


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    role: str
    is_blocked: bool
    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = 'bearer'
    expires_in: int


class Message(BaseModel):
    detail: str
