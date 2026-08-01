from decimal import Decimal
from pydantic import BaseModel, Field, model_validator
from app.models import DifficultyLevel, QuestionType

class OptionInput(BaseModel):
    option_text: str = Field(min_length=1, max_length=5000)
    option_image_url: str | None = Field(default=None, max_length=500)
    internal_sequence: int = Field(ge=1, le=100)
    is_correct: bool = False

class QuestionCreate(BaseModel):
    question_type: QuestionType
    question_text: str = Field(min_length=3, max_length=20_000)
    formatted_content: str | None = Field(default=None, max_length=50_000)
    image_url: str | None = Field(default=None, max_length=500)
    subject_public_id: str
    topic_public_id: str | None = None
    subtopic_public_id: str | None = None
    difficulty_level: DifficultyLevel
    marks: Decimal = Field(default=Decimal("1"), gt=0, le=1000)
    negative_marks: Decimal = Field(default=Decimal("0"), ge=0, le=1000)
    allow_partial_marks: bool = False
    options: list[OptionInput] = Field(default_factory=list, max_length=20)
    true_false_answer: bool | None = None
    explanation: str | None = Field(default=None, max_length=20_000)
    tags: list[str] = Field(default_factory=list, max_length=30)
    source_reference: str | None = Field(default=None, max_length=500)
    internal_notes: str | None = Field(default=None, max_length=10_000)
    language: str = Field(default="en", min_length=2, max_length=20)

    @model_validator(mode="after")
    def validate_answers(self):
        if self.negative_marks > self.marks:
            raise ValueError("Negative marks cannot exceed marks")
        if self.question_type == QuestionType.TRUE_FALSE:
            if self.true_false_answer is None:
                raise ValueError("A True or False answer is required")
            return self
        if len(self.options) < 2:
            raise ValueError("At least two answer options are required")
        sequences = [option.internal_sequence for option in self.options]
        if len(sequences) != len(set(sequences)):
            raise ValueError("Option sequences must be unique")
        correct = sum(option.is_correct for option in self.options)
        if self.question_type == QuestionType.SINGLE_CORRECT and correct != 1:
            raise ValueError("Single-correct questions require exactly one correct option")
        if self.question_type == QuestionType.MULTIPLE_CORRECT and correct < 2:
            raise ValueError("Multiple-correct questions require at least two correct options")
        return self

class QuestionUpdate(QuestionCreate):
    change_reason: str = Field(default="Question updated", min_length=3, max_length=500)

class ReviewRequest(BaseModel):
    action: str = Field(pattern="^(approve|request_changes|reject)$")
    comments: str | None = Field(default=None, max_length=5000)
    override_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def require_comments(self):
        if self.action in {"request_changes", "reject"} and not self.comments:
            raise ValueError("Review comments are required for this action")
        return self

class BulkQuestionAction(BaseModel):
    question_public_ids: list[str] = Field(min_length=1, max_length=500)
    action: str = Field(pattern="^(archive|submit_for_review)$")
    reason: str | None = Field(default=None, max_length=500)

class StudentOptionResponse(BaseModel):
    public_id: str
    option_text: str
    option_image_url: str | None
    internal_sequence: int

class StudentQuestionResponse(BaseModel):
    public_id: str
    question_type: str
    question_text: str
    formatted_content: str | None
    image_url: str | None
    language: str
    options: list[StudentOptionResponse]
