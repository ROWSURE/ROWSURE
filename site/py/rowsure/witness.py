"""Independent OCR extraction preserving raw words and confidence."""
import hashlib
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

from rowsure.contracts import Box, Fault, Witness, Word


@lru_cache(maxsize=2)
def _engine(lang):
    from rapidocr import ModelType, OCRVersion, RapidOCR
    params = {'Global.text_score': 0.0, 'Global.use_cls': False,
              'EngineConfig.onnxruntime.intra_op_num_threads': 4,
              'EngineConfig.onnxruntime.inter_op_num_threads': 2}
    if lang == 'hi':
        params.update({'Rec.lang_type': 'devanagari', 'Rec.ocr_version': OCRVersion('PP-OCRv5'),
                       'Rec.model_type': ModelType('mobile')})
    return RapidOCR(params=params)


def extract_rapidocr(page, lang='en'):
    meta = dict(run_id=page.run_id, page_hash=page.page_hash, arm=page.arm)
    base = dict(**meta, engine='rapidocr', engine_version=version('rapidocr'), box_level='word')
    if lang not in ('en', 'hi'):
        return Witness(**base, status='not_run', fault=Fault(code='LANG_MODEL_NOT_CONFIGURED'))
    try:
        from PIL import Image
        import numpy as np
        from rapidocr.main import flatten_word_results
        path = Path(page.image_path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != page.page_hash:
            raise ValueError('page hash mismatch')
        with Image.open(path) as image:
            output = _engine(lang)(np.array(image.convert('RGB')), use_cls=False,
                                   return_word_box=True, text_score=0.0)
        words = []
        if output.boxes is not None:
            for raw, score, box in flatten_word_results(output.word_results):
                box = np.asarray(box)
                xs, ys = box[:, 0], box[:, 1]
                words.append(Word(bbox=Box(x0=max(0., float(xs.min())),
                                           y0=max(0., float(ys.min())),
                                           x1=float(xs.max()), y1=float(ys.max())),
                                  raw_text=raw, confidence=float(score), confidence_scale='0-1'))
        if output.txts and not words:
            return Witness(**base, status='unreadable', raw_text='\n'.join(output.txts),
                           fault=Fault(code='MISSING_WORD_BOXES'))
        return Witness(**base, status='read' if words else 'empty', words=words,
                       raw_text='\n'.join(output.txts or ()), confidence_scale='0-1')
    except Exception as exc:
        return Witness(**base, status='not_run', fault=Fault(code='OCR_FAULT', detail=str(exc)[:300]))


def extract(page, lang='en', *, tessdata='private/tessdata'):
    """Selected Phase 1 engine. Word boxes use the original rendered pixel coordinates."""
    import tesserocr
    from PIL import Image

    meta = dict(run_id=page.run_id, page_hash=page.page_hash, arm=page.arm)
    base = dict(**meta, engine='tesserocr', engine_version=version('tesserocr'), box_level='word',
                confidence_scale='0-100')
    languages = {'en': 'eng', 'hi': 'hin', 'en+hi': 'eng+hin'}
    if lang not in languages:
        return Witness(**base, status='not_run', fault=Fault(code='LANG_MODEL_NOT_CONFIGURED'))
    try:
        data_path = Path(tessdata)
        model_hashes = [hashlib.sha256((data_path / f'{code}.traineddata').read_bytes()).digest()
                        for code in languages[lang].split('+')]
        model_hash = hashlib.sha256(b''.join(model_hashes)).hexdigest() if len(model_hashes)>1 else model_hashes[0].hex()
        path = Path(page.image_path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != page.page_hash:
            raise ValueError('page hash mismatch')
        words = []
        with Image.open(path) as image, tesserocr.PyTessBaseAPI(
            path=str(data_path.resolve()), lang=languages[lang], psm=tesserocr.PSM.AUTO
        ) as api:
            api.SetImage(image.convert('RGB'))
            api.Recognize()
            text = api.GetUTF8Text() or ''
            iterator = api.GetIterator()
            level = tesserocr.RIL.WORD
            if iterator is not None:
                while True:
                    raw = iterator.GetUTF8Text(level)
                    box = iterator.BoundingBox(level)
                    if raw and box and box[2]>box[0] and box[3]>box[1]:
                        words.append(Word(bbox=Box(x0=float(box[0]), y0=float(box[1]),
                                                   x1=float(box[2]), y1=float(box[3])),
                                          raw_text=raw, confidence=float(iterator.Confidence(level)),
                                          confidence_scale='0-100'))
                    if not iterator.Next(level):
                        break
        if text.strip() and not words:
            return Witness(**base, model_sha256=model_hash, status='unreadable', raw_text=text,
                           fault=Fault(code='MISSING_WORD_BOXES'))
        return Witness(**base, model_sha256=model_hash, status='read' if words else 'empty',
                       words=words, raw_text=text)
    except Exception as exc:
        return Witness(**base, status='not_run', fault=Fault(code='OCR_FAULT', detail=str(exc)[:300]))
