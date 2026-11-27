import json
from pathlib import Path

from PIL import Image

from app.reel import Extraction, Media, Reel
from worker import Worker

RECIPE = Extraction(category='recipe', summary='Pasta.', markdown='# Pasta\n- 200 g pasta', entities=[], sources=['audio'])


async def scraping(url: str, media_dir: Path):
    cover = media_dir / 'cover.jpg'
    Image.new('RGB', (8, 10), 'orange').save(cover, 'JPEG')
    if 'broken' in url:
        raise RuntimeError('No video or image found on the post')
    return Reel(url=url, description='pasta night', comments=[], cover=Media(url='cdn', path=str(cover), mime='image/jpeg'), duration=49.5)


async def extracting(reel: Reel):
    return RECIPE


async def run(*jobs, extract=extracting):
    lines = [json.dumps(j) + '\n' if isinstance(j, dict) else j for j in jobs]
    out = []

    async def readline():
        return lines.pop(0) if lines else ''

    await Worker(scraping, extract).run(readline, out.append)
    assert all(line.endswith('\n') for line in out)
    return [json.loads(line) for line in out]


async def test_answers_each_job_line_with_one_reply_line_and_keeps_going_after_a_bad_one():
    replies = await run(
        {'id': 'a', 'type': 'scrape', 'payload': {'url': 'https://www.instagram.com/p/broken/'}},
        'not json\n',
        '\n',
        {'id': 'b', 'type': 'nope', 'payload': {}},
        {'id': 'c', 'type': 'scrape', 'payload': {'url': 'https://www.instagram.com/p/ok/'}},
    )
    assert replies == [
        {'id': 'a', 'error': 'No video or image found on the post'},
        {'id': 'b', 'error': "Unknown Job type 'nope'"},
        {
            'id': 'c',
            'result': {
                **RECIPE.model_dump(by_alias=True),
                'thumb': ANY_JPEG,
                'duration': 49.5,
            },
        },
    ]


async def test_drops_the_thumbnail_when_the_result_would_be_over_hive_jobs_limit():
    async def long(reel: Reel):
        return RECIPE.model_copy(update={'markdown': 'x' * 61 * 1024})

    [reply] = await run({'id': 'a', 'type': 'scrape', 'payload': {'url': 'u'}}, extract=long)
    assert reply['result']['thumb'] is None



class _AnyJpeg:
    def __eq__(self, other):
        return isinstance(other, str) and other.startswith('data:image/jpeg;base64,/9j/')


ANY_JPEG = _AnyJpeg()


def test_shrink_fits_a_big_cover_under_the_cap():
    import io
    import os

    from PIL import Image

    from worker import MAX_THUMB, shrink

    # Noise compresses badly: the worst case for a real cover.
    big = Image.frombytes('RGB', (1080, 1350), os.urandom(1080 * 1350 * 3))
    buf = io.BytesIO()
    big.save(buf, 'PNG')
    out = shrink(buf.getvalue())
    assert out is not None and len(out) <= MAX_THUMB
    assert Image.open(io.BytesIO(out)).width == 360
    assert shrink(b'not an image') is None
