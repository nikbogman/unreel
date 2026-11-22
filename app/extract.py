import asyncio
import base64
import json
from collections.abc import Awaitable, Callable
from operator import attrgetter
from pathlib import Path
from typing import get_args

import httpx

from .reel import Category, EntityType, Extraction, Reel, Source

# Free tier on a Google AI Studio key. Flash-lite takes video with its audio, so one call covers speech, on-screen text and visuals.
MODEL = 'gemini-3.1-flash-lite'
API = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent'

ANSWER = {
    'type': 'object',
    'properties': {
        'category': {'type': 'string', 'enum': list(get_args(Category))},
        'summary': {'type': 'string'},
        'markdown': {'type': 'string'},
        'entities': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'type': {'type': 'string', 'enum': list(get_args(EntityType))},
                    'name': {'type': 'string'},
                    'year': {'type': ['integer', 'null']},
                    'creator': {'type': ['string', 'null']},
                },
                'required': ['type', 'name', 'year', 'creator'],
            },
        },
        'sources': {'type': 'array', 'items': {'type': 'string', 'enum': list(get_args(Source))}},
    },
    'required': ['category', 'summary', 'markdown', 'entities', 'sources'],
}

PROMPT = """You get an Instagram post: its video(s) or image(s), its caption and its top comments.
Work out what it is about and extract everything useful: from the audio, the text on screen and what is shown,
as well as from the caption and comments.

- category: what kind of post it is.
- summary: one or two sentences.
- markdown: the content itself, complete enough to use without watching the video.
  A recipe: every ingredient with its quantity (estimate one if none is given), then numbered steps, with times and temperatures.
  A tech concept: the explanation, with any code, commands or diagrams shown written out.
  Recommendations: the full list, with why each one is recommended.
  Mark anything you estimated from the video rather than read or heard, e.g. "~1 cup (estimated)".
  Format it as proper Markdown with real line breaks: a `#` title, `##` section headings (e.g. Ingredients, Steps),
  `-` bullets or `1.` numbered lists with one item per line, **bold** for names and key terms,
  fenced code blocks for code. Never run a list together into one paragraph.
- entities: every movie, show, song, book, product, place or person named or shown, with its year and creator
  (director, artist, author, brand) when known.
- sources: where the information came from.

Write in English, but keep names and titles as the original gives them."""

Extract = Callable[[Reel], Awaitable[Extraction]]


def _context(reel: Reel):
    return '\n'.join(
        [
            f'Caption: {reel.description or "(none)"}',
            'Comments, most liked first:',
            *(f'- {c.text}' for c in sorted(reel.comments, key=attrgetter('likes'), reverse=True)),
        ]
    )


async def _media_parts(reel: Reel):
    # ponytail: media goes inline in the request, so a post past Gemini's inline size limit fails; use the Files API if that bites.
    parts = []
    for m in reel.media:
        data = await asyncio.to_thread(Path(m.path).read_bytes)
        parts.append({'inlineData': {'mimeType': m.mime, 'data': base64.b64encode(data).decode()}})
    return parts


def create_extractor(api_key: str, client: httpx.AsyncClient) -> Extract:
    """Asks Gemini what the post is about and what it says."""

    async def extract(reel: Reel):
        res = await client.post(
            API,
            headers={'x-goog-api-key': api_key},
            json={
                'contents': [{'parts': [*await _media_parts(reel), {'text': PROMPT}, {'text': _context(reel)}]}],
                'generationConfig': {'responseMimeType': 'application/json', 'responseJsonSchema': ANSWER},
            },
            timeout=300,
        )
        if res.is_error:
            raise RuntimeError(f'Gemini failed with {res.status_code}: {res.text}')
        try:
            return Extraction.model_validate(json.loads(res.json()['candidates'][0]['content']['parts'][0]['text']))
        except (KeyError, IndexError, TypeError, ValueError):
            raise RuntimeError('Gemini returned no usable answer') from None

    return extract
