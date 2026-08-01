from pydantic import BaseModel, Field, model_validator

class AttemptStartRequest(BaseModel):
    device_id: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
    instructions_accepted: bool
    declaration_accepted: bool
    identity_confirmed: bool = False
    request_id: str = Field(min_length=8, max_length=100)

    @model_validator(mode="after")
    def require_acceptance(self):
        if not self.instructions_accepted or not self.declaration_accepted:
            raise ValueError("Instructions and declaration must be accepted")
        return self

class AnswerSaveRequest(BaseModel):
    selected_option_ids: list[str] = Field(default_factory=list, max_length=20)
    is_marked_for_review: bool = False
    save_version: int = Field(default=0, ge=0)
    request_id: str = Field(min_length=8, max_length=100)

class NavigationRequest(BaseModel):
    attempt_question_public_id: str

class AttemptEventRequest(BaseModel):
    event_type: str = Field(pattern=r"^(full_screen_entered|full_screen_exited|tab_hidden|tab_visible|network_disconnected|network_reconnected|submission_opened)$")
    metadata: dict | None = None

class AttemptSubmitRequest(BaseModel):
    confirmed: bool
    request_id: str = Field(min_length=8, max_length=100)

class DeviceOverrideRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500)
