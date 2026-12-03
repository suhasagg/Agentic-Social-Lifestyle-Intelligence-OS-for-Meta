from typing import Literal
from datetime import datetime
from pydantic import BaseModel, Field, HttpUrl, model_validator

class Profile(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=30)
    city: str = Field(default="", max_length=120)
    currency: str = Field(default="INR", pattern="^[A-Z]{3}$")
    sharing: bool = False

class Experience(BaseModel):
    id: str = Field(pattern="^[a-zA-Z0-9_-]{1,80}$")
    title: str = Field(min_length=1,max_length=180)
    kind: Literal["dining","entertainment","travel","social","immersive","commerce"]
    city: str = Field(min_length=1,max_length=120)
    tags: list[str] = Field(default_factory=list,max_length=30)
    starts: datetime
    ends: datetime
    price_minor: int = Field(ge=0,le=100000000)
    currency: str = Field(pattern="^[A-Z]{3}$")
    source: HttpUrl
    bookable: bool = False
    @model_validator(mode="after")
    def dates(self):
        if self.starts.utcoffset() is None or self.ends.utcoffset() is None or self.ends <= self.starts:
            raise ValueError("Use timezone-aware start/end and positive duration")
        return self

class PlanRequest(BaseModel):
    intent: str = Field(min_length=1,max_length=2000)
    city: str = Field(min_length=1,max_length=120)
    starts: datetime
    ends: datetime
    budget_minor: int = Field(ge=0,le=100000000)
    currency: str = Field(default="INR",pattern="^[A-Z]{3}$")
    members: list[str] = Field(default_factory=list,max_length=12)
    session_id: str | None = Field(default=None,pattern="^[a-zA-Z0-9_-]{1,80}$")
    model_routing: bool = False
    memory_enabled: bool = True
    travel_buffer_minutes: int = Field(default=15,ge=0,le=180)
    excluded_ids: list[str] = Field(default_factory=list,max_length=100)
    @model_validator(mode="after")
    def dates(self):
        if self.starts.utcoffset() is None or self.ends.utcoffset() is None or self.ends <= self.starts:
            raise ValueError("Use timezone-aware start/end and positive duration")
        return self

class Memory(BaseModel):
    category: Literal["episodic","semantic","procedural","multimodal"] = "episodic"
    tags: list[str] = Field(default_factory=list,max_length=20)
    happened_at: datetime | None = None
    importance: float = Field(default=0.5,ge=0,le=1)
    allow_embedding_provider: bool = False
    title: str = Field(min_length=1,max_length=160)
    note: str = Field(min_length=1,max_length=4000)
    media_url: HttpUrl | None = None

class ActionRequest(BaseModel):
    kind: Literal["booking","instagram_reel","facebook_post","whatsapp_template","messenger_reply"]
    experience_id: str | None = None
    recipient: str | None = Field(default=None,max_length=80)
    text: str = Field(default="",max_length=2000)
    media_url: HttpUrl | None = None
    template: str | None = Field(default=None,max_length=100)
    language: str = Field(default="en_US",max_length=12)

class Capture(BaseModel):
    context: str = Field(min_length=1,max_length=1000)
    consent: bool
