import json

import httpx
import pytest

from app.extract import create_extractor
from app.reel import Comment, Entity, Media, Reel
from app.scrape import cover_url, media_urls

POST_URL = 'https://www.instagram.com/p/DNBbfSkMPuy/'


def mock_client(handle):
    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def test_media_urls_take_the_best_video_or_image_of_each_slide():
    assert media_urls({'video_versions': [{'url': 'v-hd'}, {'url': 'v-sd'}]}) == ['v-hd']
    assert media_urls(
        {'carousel_media': [{'image_versions2': {'candidates': [{'url': 'img'}]}}, {'video_versions': [{'url': 'vid'}]}]}
    ) == ['img', 'vid']


def test_cover_url_takes_the_smallest_image_that_is_still_a_usable_thumbnail():
    sizes = {'candidates': [{'url': 'big', 'width': 1080}, {'url': 'tiny', 'width': 150}, {'url': 'small', 'width': 320}]}
    assert cover_url({'image_versions2': sizes}) == 'small'
    assert cover_url({'carousel_media': [{'image_versions2': sizes}, {}]}) == 'small'
    assert cover_url({}) is None


# Extraction


def gemini(answer: dict | None, sent: list, status=200):
    def handle(request: httpx.Request):
        sent.append(json.loads(request.content))
        if status != 200:
            return httpx.Response(status, text='quota exceeded')
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': json.dumps(answer)}]}}]})

    return create_extractor('KEY', mock_client(handle))


def reel_with_video(tmp_path):
    video = tmp_path / 'v.mp4'
    video.write_bytes(b'mp4bytes')
    return Reel(
        url=POST_URL,
        description='5 movies for tonight',
        comments=[
            Comment(author='a', text='first', likes=1, created_at='2026-10-04T00:00:00.000Z'),
            Comment(author='b', text='most liked', likes=40, created_at='2026-10-04T00:00:00.000Z'),
        ],
        media=[Media(url='https://cdn/v.mp4', path=str(video), mime='video/mp4')],
    )


ANSWER = {
    'category': 'movie',
    'summary': 'Two picks.',
    'markdown': '1. Heat\n2. Severance',
    'entities': [
        {'type': 'movie', 'name': 'Heat', 'year': 1995, 'creator': 'Michael Mann'},
        {'type': 'tv', 'name': 'Severance', 'year': None, 'creator': None},
        {'type': 'music', 'name': 'Hurt', 'year': 2002, 'creator': 'Johnny Cash'},
    ],
    'sources': ['audio', 'caption'],
}


async def test_sends_the_video_inline_with_the_caption_and_comments_most_liked_first(tmp_path):
    sent = []
    await gemini(ANSWER, sent)(reel_with_video(tmp_path))
    video, prompt, context = sent[0]['contents'][0]['parts']
    assert video == {'inlineData': {'mimeType': 'video/mp4', 'data': 'bXA0Ynl0ZXM='}}
    assert 'recipe' in prompt['text']
    assert context['text'].index('most liked') < context['text'].index('first')
    assert '5 movies for tonight' in context['text']


async def test_returns_geminis_extraction(tmp_path):
    result = await gemini(ANSWER, [])(reel_with_video(tmp_path))
    assert result.entities == [
        Entity(type='movie', name='Heat', year=1995, creator='Michael Mann'),
        Entity(type='tv', name='Severance'),
        Entity(type='music', name='Hurt', year=2002, creator='Johnny Cash'),
    ]
    assert result.markdown == ANSWER['markdown']


async def test_raises_when_gemini_errors_so_the_job_fails(tmp_path):
    with pytest.raises(RuntimeError, match='Gemini failed with 429'):
        await gemini(None, [], status=429)(reel_with_video(tmp_path))


async def test_raises_when_geminis_answer_does_not_fit_the_schema(tmp_path):
    with pytest.raises(RuntimeError, match='no usable answer'):
        await gemini({'category': 'astrology'}, [])(reel_with_video(tmp_path))
