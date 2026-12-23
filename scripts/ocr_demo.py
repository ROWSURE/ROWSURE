import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from rowsure.contracts import Fault  # noqa: E402
from rowsure.ingest import render  # noqa: E402
from rowsure.witness import extract  # noqa: E402


def main():
    out=ROOT/'private/phase1'
    page=render((out/'nit-calicut.pdf').read_bytes(),0,output_dir=out/'rendered')
    if isinstance(page,Fault):
        raise RuntimeError(page)
    witness=extract(page)
    (out/'nit-witness.json').write_text(witness.model_dump_json(indent=2),encoding='utf-8')
    (out/'nit-page.json').write_text(page.model_dump_json(indent=2),encoding='utf-8')
    print(json.dumps({'status':witness.status,'boxes':len(witness.words), 'fault':str(witness.fault)}))
    from PIL import Image, ImageDraw
    with Image.open(page.image_path) as image:
        draw=ImageDraw.Draw(image)
        for word in witness.words:
            b=word.bbox
            draw.rectangle((b.x0,b.y0,b.x1,b.y1),outline='red',width=2)
        image.save(out/'nit-boxes.png')


if __name__=='__main__':
    main()
