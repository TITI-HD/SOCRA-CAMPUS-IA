from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=10, max_length=128)


class CourseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    description: str = ""
    subject: str = "Général"


class CourseUpdate(BaseModel):
    expected_version: int
    title: str | None = None
    description: str | None = None
    subject: str | None = None


class TutorChatRequest(BaseModel):
    course_id: str
    message: str = Field(min_length=1, max_length=6000)
    session_id: str | None = None


class QuizAnswerInput(BaseModel):
    question_id: str
    selected_index: int = Field(ge=0, le=10)


class QuizSubmitRequest(BaseModel):
    answers: list[QuizAnswerInput]


class QuizGenerateRequest(BaseModel):
    count: int = Field(default=10, ge=3, le=25)
    difficulty: str = Field(default="progressive", pattern="^(easy|medium|hard|progressive)$")


class LessonGenerateRequest(BaseModel):
    instruction: str = "Construis une leçon structurée, claire et fidèle aux documents du cours."


class LessonUpdateRequest(BaseModel):
    expected_version: int
    title: str | None = None
    objectives: list[str] | None = None
    content: dict | None = None


class MeetingCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    duration: int = Field(default=90, ge=10, le=480)


class MeetingJoinRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    role: str = Field(default="VIEWER", pattern="^(VIEWER|MODERATOR)$")


class CourseMemberCreate(BaseModel):
    email: str
    role: str = Field(default="editor", pattern="^(editor|reviewer)$")


class LearnerNoteCreate(BaseModel):
    title: str = Field(default="Mes notes", min_length=2, max_length=180)
    content: str = Field(min_length=3, max_length=12000)


class AdminRoleUpdate(BaseModel):
    role: str = Field(pattern="^(student|teacher|admin)$")


class AdminActiveUpdate(BaseModel):
    active: bool


class FlashcardGenerateRequest(BaseModel):
    count: int = Field(default=12, ge=3, le=30)


class FlashcardReviewRequest(BaseModel):
    quality: int = Field(ge=0, le=5)


class StudyChatSessionCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    course_id: str | None = None
    document_ids: list[str] | None = Field(default=None, max_length=100)


class StudyChatMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=6000)
