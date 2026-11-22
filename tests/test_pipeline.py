import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.extract import create_extractor
from app.reel import Comment, Entity, Extraction, Media, Reel
from app.scrape import media_urls
from app.service import create_app, open_db

URL = 'https://www.instagram.com/reel/DNBbfSkMPuy/'
POST_URL = 'https://www.instagram.com/p/DNBbfSkMPuy/'
RECIPE = Extraction(
    category='recipe', summary='Pasta.', markdown='## Ingredients\n- 200 g pasta', entities=[], sources=['audio', 'onscreen_text']
)


def mock_client(handle):
    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def run_service(tmp_path, scrape, extract, callbacks: list | None = None):
    def handle(request: httpx.Request):
        if callbacks is not None:
            callbacks.append(json.loads(request.content))
        return httpx.Response(200)

    return TestClient(create_app(open_db(str(tmp_path / 'jobs.db')), scrape, extract, mock_client(handle)))


def wait(client: TestClient, id: str):
    for _ in range(200):
        job = client.get(f'/jobs/{id}').json()
        if job['status'] in ('done', 'failed'):
            return job
    raise AssertionError('job never finished')


async def scraping(url: str):
    return Reel(url=url, description='pasta night', comments=[])


async def extracting(reel: Reel):
    return RECIPE


def test_rejects_urls_that_are_not_instagram_posts_and_404s_unknown_jobs(tmp_path):
    with run_service(tmp_path, scraping, extracting) as client:
        assert client.post('/jobs', json={'url': 'https://example.com/reel/x/'}).status_code == 400
        assert client.post('/jobs', json={'url': URL, 'callbackUrl': 'not a url'}).status_code == 422
        assert client.get('/jobs/00000000-0000-0000-0000-000000000000').status_code == 404


def test_a_job_stores_its_scrape_and_extraction_and_calls_back(tmp_path):
    callbacks = []
    with run_service(tmp_path, scraping, extracting, callbacks) as client:
        id = client.post('/jobs', json={'url': URL, 'callbackUrl': 'http://hook.test/done'}).json()['id']
        job = wait(client, id)
    assert job['status'] == 'done'
    assert job['url'] == POST_URL
    assert job['reel']['description'] == 'pasta night'
    assert job['result']['markdown'] == '## Ingredients\n- 200 g pasta'
    assert callbacks == [job]


def test_retrying_a_job_that_failed_in_extraction_reuses_its_scrape(tmp_path):
    scraped, attempts = [], []

    async def scrape(url: str):
        scraped.append(url)
        return await scraping(url)

    async def flaky(reel: Reel):
        attempts.append(reel)
        if len(attempts) == 1:
            raise RuntimeError('Gemini failed with 429')
        return RECIPE

    with run_service(tmp_path, scrape, flaky) as client:
        id = client.post('/jobs', json={'url': URL}).json()['id']
        assert wait(client, id)['error'] == 'Gemini failed with 429'
        assert client.post(f'/jobs/{id}/retry').status_code == 202
        assert wait(client, id)['status'] == 'done'
        assert client.post(f'/jobs/{id}/retry').status_code == 404, 'only a failed job is retried'
    assert scraped == [POST_URL]


def test_jobs_survive_a_restart(tmp_path):
    with run_service(tmp_path, scraping, extracting) as client:
        id = client.post('/jobs', json={'url': URL}).json()['id']
        wait(client, id)
    with run_service(tmp_path, scraping, extracting) as client:
        assert client.get(f'/jobs/{id}').json()['status'] == 'done'


def test_media_urls_take_the_best_video_or_image_of_each_slide():
    assert media_urls({'video_versions': [{'url': 'v-hd'}, {'url': 'v-sd'}]}) == ['v-hd']
    assert media_urls(
        {'carousel_media': [{'image_versions2': {'candidates': [{'url': 'img'}]}}, {'video_versions': [{'url': 'vid'}]}]}
    ) == ['img', 'vid']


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
