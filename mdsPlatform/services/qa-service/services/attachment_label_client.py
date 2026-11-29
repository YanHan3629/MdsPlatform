"""Collect bounded OCR observations for the exact user images sent to Qwen."""

import json
import os
import re
from time import monotonic
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = build_opener(ProxyHandler({}), _NoRedirect)
_RECIPE = 'attachment-label-double-ocr-1'
_LABEL = re.compile(r'[A-Za-z\u3400-\u9fff][A-Za-z\u3400-\u9fff _-]{1,63}')
_VALUE = re.compile(r'[+-]?[0-9]{1,12}(?:\.[0-9]{1,8})?')
_UNIT = re.compile(r'[A-Za-z\u3400-\u9fffμµ℃°]{1,8}')
_ENDPOINT = os.environ.get('QA_ATTACHMENT_LABEL_BASE_URL', 'http://127.0.0.1:18083').rstrip('/') + '/internal/v1/evidence/attachment-labels'
_DRAWING_UNITS = {'mm','cm','m','um','μm','毫米','厘米','米','微米'}
_ELECTRICAL_UNITS = {'v', 'hz', '伏', '伏特', '赫兹'}
INSPECTION_RECIPE = 'attachment-inspection-rows-double-ocr-1'
_REPORT_ID = re.compile(r'[A-Z]{2,12}-[A-Z0-9]{4,24}')
_SAMPLE_REFERENCE = re.compile(r'(?<![A-Z0-9-])(?:[A-Z]{2,12}-[A-Z0-9]{4,24}-)?S[0-9]{1,4}(?![A-Z0-9-])', re.I)


def asks_inspection_samples(question):
    return all(re.search(pattern, question) for pattern in
               (r'样品|试样|逐件', r'实测|测得|量得', r'孔径|直径|尺寸|长度|宽度|厚度'))


def scope_inspection_samples(question, labels):
    requested = {match.group().upper() for match in _SAMPLE_REFERENCE.finditer(question)}
    if not requested:
        return labels, None
    rows = labels.get('inspectionRows', []) if labels and labels.get('recipe') == INSPECTION_RECIPE else []
    selected = []
    covered = set()
    for row in rows:
        sample = row['sampleId']
        names = {sample, 'S' + sample.rsplit('-S', 1)[1]}
        if names & requested:
            selected.append(row)
            covered.update(names & requested)
    details = {'version': 'inspection-sample-scope-1', 'requestedCount': len(requested),
               'observedCount': len(rows), 'matchedCount': len(covered), 'unmatchedCount': len(requested - covered)}
    return ({**labels, 'inspectionRows': selected} if labels else None), details


def _bounded_box(box, width, height):
    return (isinstance(box, list) and len(box) == 4 and all(type(n) is int for n in box)
            and 0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height)


def _inspection_result(labels, part):
    if set(labels) != {'recipe', 'width', 'height', 'imageSha256', 'inspectionReport', 'inspectionRows'}:
        return None
    report, rows = labels['inspectionReport'], labels['inspectionRows']
    width, height = part['width'], part['height']
    if not isinstance(rows, list) or len(rows) > 12:
        return None
    if report is None:
        return labels if not rows else None
    if (set(report) != {'reportId', 'bbox'} or not _REPORT_ID.fullmatch(report['reportId'])
            or not _bounded_box(report['bbox'], width, height)):
        return None
    known = set()
    for row in rows:
        if (set(row) != {'sampleId', 'valueText', 'unitText', 'verdict', 'bbox'}
                or not re.fullmatch(re.escape(report['reportId']) + r'-S[0-9]{1,4}', row['sampleId'])
                or row['sampleId'] in known or not _VALUE.fullmatch(row['valueText'])
                or row['unitText'] not in {'mm', 'cm'} or row['verdict'] not in {'合格', '不合格'}
                or not _bounded_box(row['bbox'], width, height)):
            return None
        known.add(row['sampleId'])
    return labels


def _image_labels(part, token, timeout, *, inspection=False):
    payload = {'imageSha256': part['sha256'], 'imageBase64': part['url'].split(',', 1)[1]}
    if inspection:
        payload['inspectionRows'] = True
    body = json.dumps(payload).encode()
    request = Request(_ENDPOINT, data=body, headers={
        'Content-Type': 'application/json',
        'X-MDS-Attachment-Label-Token': token,
    })
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            raw = response.read(24577)
        if len(raw) > 24576:
            return None
        labels = json.loads(raw)
        if (
            labels['recipe'] != (INSPECTION_RECIPE if inspection else _RECIPE)
            or labels['imageSha256'] != part['sha256']
            or (labels['width'], labels['height']) != (part['width'], part['height'])
        ):
            return None
        if inspection:
            return _inspection_result(labels, part)
        if not isinstance(labels['observations'], list) or not 0 <= len(labels['observations']) <= 12:
            return None
        if 'drawingUnitRecipe' in labels:
            if labels['drawingUnitRecipe'] != 'drawing-unit-double-ocr-1':
                return None
            units = labels.get('drawingUnits')
            if not isinstance(units,list) or len(units)>4:
                return None
            for entry in units:
                box = entry.get('bbox')
                if (set(entry) != {'unitText','bbox'} or entry['unitText'] not in _DRAWING_UNITS
                    or not isinstance(box,list) or len(box)!=4 or any(type(v) is not int for v in box)
                    or not 0 <= box[0] < box[2] <= part['width'] or not 0 <= box[1] < box[3] <= part['height']):
                    return None
            if len({entry['unitText'] for entry in units})>1:
                return None
        elif labels.get('drawingUnits'):
            return None
        if not labels['observations'] and not labels.get('drawingUnits'):
            return None
        for item in labels['observations']:
            box = item['bbox']
            if (
                set(item) != {'label', 'valueText', 'unitText', 'bbox'}
                or not _LABEL.fullmatch(item['label'])
                or not _VALUE.fullmatch(item['valueText'])
                or (item['unitText'] is not None and not _UNIT.fullmatch(item['unitText']))
                or not isinstance(box, list) or len(box) != 4 or any(type(n) is not int for n in box)
                or not 0 <= box[0] < box[2] <= part['width']
                or not 0 <= box[1] < box[3] <= part['height']
            ):
                return None
    except (OSError, URLError, ValueError, KeyError, TypeError):
        return None
    return labels


def collect(parts, budget, *, include_electrical=True, inspection=False):
    token = os.environ.get('QA_ATTACHMENT_LABEL_TOKEN')
    if not token or not parts:
        return {}
    deadline = monotonic() + min(11.0 if inspection else 9.0, max(0.0, budget.remaining() - 12.0))
    results = {}
    for part in parts:
        timeout = min(10.0 if inspection else 6.0, deadline - monotonic(), budget.remaining())
        if timeout < 0.5:
            break
        labels = _image_labels(part, token, timeout, inspection=inspection)
        if not labels:
            continue
        if inspection:
            results[part['sourceId']] = labels
            continue
        if not include_electrical:
            observations = [entry for entry in labels['observations']
                            if (entry['unitText'] or '').casefold() not in _ELECTRICAL_UNITS]
            labels = {**labels, 'observations': observations}
        if labels['observations'] or labels.get('drawingUnits'):
            results[part['sourceId']] = labels
    return results
