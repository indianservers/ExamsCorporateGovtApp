from datetime import date, datetime
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

class StudentCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    phone_number: str | None = Field(default=None, max_length=20)
    username: str = Field(min_length=3, max_length=64)
    student_code: str = Field(min_length=2, max_length=50)
    registration_number: str | None = Field(default=None, max_length=100)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=30)
    institution_name: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=150)
    identification_type: str | None = Field(default=None, max_length=50)
    identification_number: str | None = Field(default=None, max_length=100)
    group_public_id: str | None = None
    initial_password: str | None = Field(default=None, min_length=12, max_length=128)
    generate_password: bool = False
    status: str = Field(default="active", pattern="^(pending|active|suspended|locked)$")

    @model_validator(mode="after")
    def password_source(self):
        if not self.initial_password and not self.generate_password:
            raise ValueError("Provide an initial password or enable password generation")
        return self

class StudentUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, max_length=20)
    username: str | None = Field(default=None, min_length=3, max_length=64)
    registration_number: str | None = Field(default=None, max_length=100)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=30)
    institution_name: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=150)
    identification_type: str | None = Field(default=None, max_length=50)
    identification_number: str | None = Field(default=None, max_length=100)

class StudentSelfUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone_number: str | None = Field(default=None, max_length=20)
    profile_photo_url: str | None = Field(default=None, max_length=500)
    institution_name: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=150)

class StatusAction(BaseModel):
    action: str = Field(pattern="^(activate|suspend|lock|unlock|archive|restore)$")
    reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def required_reason(self):
        if self.action in {"suspend", "lock", "archive"} and not self.reason:
            raise ValueError("A reason is required for this action")
        return self

class PasswordAdminReset(BaseModel):
    send_reset_link: bool = True
    generate_temporary_password: bool = False

class GroupCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=50)
    description: str | None = Field(default=None, max_length=1000)

class GroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)

class MembershipChange(BaseModel):
    student_public_ids: list[str] = Field(min_length=1, max_length=500)

class AdminCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    username: str = Field(min_length=3, max_length=64)
    phone_number: str | None = Field(default=None, max_length=20)
    employee_code: str = Field(min_length=2, max_length=50)
    designation: str | None = Field(default=None, max_length=150)
    department: str | None = Field(default=None, max_length=150)
    role_codes: list[str] = Field(min_length=1)
    initial_password: str = Field(min_length=12, max_length=128)

class AdminUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone_number: str | None = Field(default=None, max_length=20)
    designation: str | None = Field(default=None, max_length=150)
    department: str | None = Field(default=None, max_length=150)

class RoleAssignment(BaseModel):
    role_codes: list[str] = Field(min_length=1)

class AuditQuery(BaseModel):
    user_public_id: str | None = None
    action: str | None = None
    entity_type: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
