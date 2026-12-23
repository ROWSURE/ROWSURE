"""Bounded, isolated rendering of one full PDF or image page."""
import hashlib
import io
import multiprocessing as mp
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from rowsure.contracts import Fault, Page

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 12_000_000
MAX_PAGES = 10


def _worker(data, index, dpi, path, conn):
    try:
        import os
        if os.name == 'posix':
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
        from PIL import Image, ImageOps
        Image.MAX_IMAGE_PIXELS = MAX_PIXELS
        if data.startswith(b'%PDF-'):
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(data)
            if len(doc) > MAX_PAGES or index >= len(doc):
                raise ValueError('page count or page index exceeds limit')
            page = doc[index]
            scale = dpi / 72
            width, height = page.get_size()
            if (width * scale + 1) * (height * scale + 1) > MAX_PIXELS:
                raise ValueError('pixel limit exceeded')
            image = page.render(scale=scale).to_pil().convert('RGB')
            doc.close()
            transform = [scale, 0.0, 0.0, -scale, 0.0, float(image.height)]
        else:
            if index != 0:
                raise ValueError('image has only one page')
            with Image.open(io.BytesIO(data), formats=['PNG', 'JPEG']) as source:
                if source.width * source.height > MAX_PIXELS:
                    raise ValueError('pixel limit exceeded')
                image = ImageOps.exif_transpose(source).convert('RGB')
            transform = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        image.save(path, format='PNG')
        conn.send((image.width, image.height, transform))
    except Exception as exc:
        conn.send(('DECODE_FAULT', str(exc)[:300]))
    finally:
        conn.close()


def render(data: bytes, page_index: int, *, output_dir='private/rendered', run_id='ingest',
           arm='F', dpi=200, timeout=20):
    if not data or len(data) > MAX_BYTES or type(page_index) is not int or page_index < 0:
        return Fault(code='INPUT_LIMIT', detail='invalid bytes or page index')
    if not (data.startswith(b'%PDF-') or data.startswith(b'\x89PNG\r\n\x1a\n')
            or data.startswith(b'\xff\xd8\xff')):
        return Fault(code='WRONG_TYPE', detail='expected PDF, PNG or JPEG')
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context('spawn')
    with TemporaryDirectory(dir=output) as tmp:
        path = Path(tmp) / 'page.png'
        receiver, sender = ctx.Pipe(duplex=False)
        process = ctx.Process(target=_worker, args=(data, page_index, dpi, path, sender))
        process.start()
        sender.close()
        try:
            import psutil
            deadline = time.monotonic() + timeout
            monitor = psutil.Process(process.pid)
            while not receiver.poll(0.05):
                if time.monotonic() > deadline:
                    return Fault(code='DECODE_TIMEOUT', detail='decoder exceeded deadline')
                try:
                    if monitor.memory_info().rss > 2*1024**3:
                        return Fault(code='DECODE_MEMORY', detail='decoder exceeded memory limit')
                except psutil.NoSuchProcess:
                    return Fault(code='DECODE_FAULT', detail='decoder exited without record')
            report = receiver.recv()
            if len(report) == 2:
                return Fault(code=report[0], detail=report[1])
            width, height, transform = report
            image_bytes = path.read_bytes()
            page_hash = hashlib.sha256(image_bytes).hexdigest()
            target = output / f'{page_hash}.png'
            path.replace(target)
        except (EOFError, OSError) as exc:
            return Fault(code='DECODE_FAULT', detail=type(exc).__name__)
        finally:
            receiver.close()
            if process.is_alive():
                process.terminate()
            process.join()
        return Page(run_id=run_id, arm=arm, page_hash=page_hash,
                    page_id=f'{page_hash[:16]}-{page_index}',
                    source_sha256=hashlib.sha256(data).hexdigest(), page_index=page_index,
                    image_path=str(target), width=width, height=height, dpi=dpi,
                    transform=transform)
