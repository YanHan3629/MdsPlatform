"""Confirm literal sample rows against two OCR passes on the QA image."""

from collections import Counter, defaultdict
from decimal import Decimal
from io import BytesIO
from math import ceil, floor
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic
import unicodedata

from PIL import Image

from professional.document_native import OCR_LANGUAGES, recognize


RECIPE = 'attachment-inspection-rows-double-ocr-1'
_DASHES = str.maketrans('‐‑–—−', '-----')
_REPORT_ID = r'[A-Z]{2,12}\s*-\s*[A-Z0-9]{4,24}'
_TITLE = re.compile(rf'(?:来\s*料\s*检\s*验|检\s*验\s*报\s*告)\s*[:：]?\s*({_REPORT_ID})[。.]?', re.I)
_SAMPLE_START = re.compile(r'[A-Z0-9]{2,12}\s*-\s*[A-Z0-9]{4,24}\s*-\s*S\s*[0-9]{1,4}\s*[:=]', re.I)
_SAMPLE = re.compile(
    rf'(?P<id>{_REPORT_ID}\s*-\s*S\s*[0-9]{{1,4}})\s*[:=]\s*'
    r'(?P<value>[+-]?[0-9]{1,9}(?:\.[0-9]{1,8})?)\s*(?P<unit>mm|cm|毫米|厘米)\s*'
    r'[;，,]\s*(?P<verdict>不\s*合\s*格|合\s*格)[。.]?',
    re.I,
)


def _normalize(text):
    return unicodedata.normalize('NFKC', text).translate(_DASHES).strip().rstrip('。.').rstrip()


def _line(text):
    text = _normalize(text)
    title = _TITLE.fullmatch(text)
    if title:
        return ('report', re.sub(r'\s+', '', title[1]).upper())
    sample = _SAMPLE.fullmatch(text)
    if sample:
        unit = {'毫米': 'mm', '厘米': 'cm'}.get(sample['unit'], sample['unit'].lower())
        return ('sample', re.sub(r'\s+', '', sample['id']).upper(),
                Decimal(sample['value']), unit, re.sub(r'\s+', '', sample['verdict']))
    return ()


def _read_line(crop, target, deadline, language, scale):
    crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.BICUBIC).save(target)
    completed = subprocess.run(
        ['tesseract', str(target), 'stdout', '-l', language, '--psm', '7'],
        capture_output=True, encoding='utf-8', timeout=max(0.1, deadline - monotonic()),
        env={**os.environ, 'OMP_THREAD_LIMIT': '1'},
    )
    return _line(completed.stdout) if not completed.returncode else ()


def observe(raw, seconds):
    deadline = monotonic() + seconds
    with Image.open(BytesIO(raw)) as original:
        if (original.format != 'PNG' or getattr(original, 'n_frames', 1) != 1
                or original.width * original.height > 2_097_152):
            raise ValueError('ATTACHMENT_INSPECTION_IMAGE_UNSUPPORTED')
        original.load()
        width, height = original.size
        image = original.convert('L')
        enlarged = image.resize((width * 2, height * 2), Image.Resampling.BICUBIC)
    result = recognize(enlarged, to_source=lambda b: [floor(b[0]/2), floor(b[1]/2), ceil(b[2]/2), ceil(b[3]/2)],
                       timeout_seconds=max(0.1, deadline - monotonic()))
    lines = defaultdict(list)
    for word in result['words']:
        lines[word['block'], word['paragraph'], word['line']].append(word)
    confirmed = []
    with TemporaryDirectory(prefix='mds-inspection-ocr-') as directory:
        crop_file = Path(directory) / 'line.png'
        for words in list(lines.values())[:160]:
            if len(confirmed) > 12 or deadline - monotonic() < 0.2:
                break
            line = _normalize(' '.join(word['text'] for word in words))
            title = _line(line) if _TITLE.fullmatch(line) else ()
            sample = _SAMPLE_START.match(line)
            if not (title or sample):
                continue
            boxes = [word['bbox'] for word in words]
            left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
            right, bottom = max(b[2] for b in boxes), max(b[3] for b in boxes)
            margin = max(3, (bottom - top) // 4)
            crop_box = (max(0, left-margin), max(0, top-margin), min(width, right+margin), min(height, bottom+margin))
            crop = image.crop(crop_box)
            try:
                first = _read_line(crop, crop_file, deadline, OCR_LANGUAGES, 3)
                if title:
                    second = title
                elif first and first[0] == 'sample':
                    second = _read_line(crop, crop_file, deadline, 'eng+chi_sim', 3)
                else:
                    continue
            except subprocess.TimeoutExpired:
                break
            if first and second == first:
                confirmed.append((first, [left, top, right, bottom]))
    reports = [(fields[1], box) for fields, box in confirmed if fields[0] == 'report']
    samples = [(fields, box) for fields, box in confirmed if fields[0] == 'sample']
    result = {'recipe': RECIPE, 'width': width, 'height': height, 'inspectionReport': None, 'inspectionRows': []}
    if len(reports) != 1 or len(confirmed) > 12:
        return result
    (report, box), = reports
    counts = Counter(fields[1] for fields, _ in samples)
    result['inspectionReport'] = {'reportId': report, 'bbox': box}
    result['inspectionRows'] = [
        {'sampleId': fields[1], 'valueText': format(fields[2], 'f'), 'unitText': fields[3],
         'verdict': fields[4], 'bbox': box}
        for fields, box in samples if counts[fields[1]] == 1 and fields[1].rsplit('-S', 1)[0] == report
    ]
    return result
