from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)
]
Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_]+$",
    ),
]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)
]
CategoryName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Description = Annotated[str, StringConstraints(max_length=2000)]
Priority = Annotated[int, Field(ge=1, le=3, strict=True)]
ID = Annotated[int, Field(gt=0, strict=True)]
Status = Literal["pending", "completed"]


class Schema(BaseModel):
    # Reject unexpected fields, and allow reading ORM objects.
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class Register(Schema):
    first_name: Name
    last_name: Name
    username: Username
    password: Password


class Login(Schema):
    username: Username
    password: Password


class UserOut(Schema):
    id: int
    first_name: str
    last_name: str
    username: str


class PasswordChange(Schema):
    old_password: Password
    new_password: Password


class Refresh(Schema):
    refresh_token: str


class Tokens(Schema):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class CategoryIn(Schema):
    name: CategoryName


class CategoryOut(CategoryIn):
    id: int


class TaskIn(Schema):
    title: Title
    description: Description | None = None
    category_id: ID | None = None
    priority: Priority = 2
    due_date: date | None = None


class TaskPatch(Schema):
    title: Title | None = None
    description: Description | None = None
    category_id: ID | None = None
    priority: Priority | None = None
    due_date: date | None = None

    @model_validator(mode="after")
    def check_fields(self):
        for field in ("title", "priority"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class StatusChange(Schema):
    status: Status


class TaskOut(TaskIn):
    id: int
    status: Status
    created_at: datetime
    completed_at: datetime | None


class TaskPage(Schema):
    items: list[TaskOut]
    total: int
    offset: int
    limit: int


class Prediction(Schema):
    estimated_minutes: float | None
    samples: int
    source: Literal["category", "history", "none"]
