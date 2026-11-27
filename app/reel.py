from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class Api(BaseModel):
    """A request or response body. Fields are snake_case here and camelCase on the wire."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def iso(d: datetime):
    """A UTC ISO timestamp to the millisecond, e.g. 2026-01-01T00:00:00.000Z."""
    return d.astimezone(UTC).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


class Comment(Api):
    author: str
    text: str
    likes: int
    created_at: str


class Media(Api):
    """A video or image of the post, downloaded to path."""

    url: str
    path: str
    mime: str


class Reel(Api):
    """Everything scraped from the post: the raw input to extraction."""

    url: str
    description: str | None
    comments: list[Comment]
    media: list[Media] = []
    # A small cover image, for the app's thumbnail.
    cover: Media | None = None
    duration: float | None = None


Category = Literal['recipe', 'movie', 'music', 'tech', 'product', 'place', 'other']
EntityType = Literal['movie', 'tv', 'music', 'book', 'product', 'place', 'person', 'other']
Source = Literal['caption', 'comments', 'audio', 'onscreen_text', 'visual']


class Entity(Api):
    """A named thing the reel mentions or shows."""

    type: EntityType
    name: str
    year: int | None = None
    creator: str | None = None


class Extraction(Api):
    """What the reel is about. markdown holds the content itself: the recipe, the explained concept, the list."""

    category: Category
    summary: str
    markdown: str
    entities: list[Entity]
    sources: list[Source]
