"""Run after the notebook's installation and reviewed download cells."""
import json
import platform
import sys
from pathlib import Path

import torch
from PIL import Image, ImageDraw, ImageFont
from rowsure.patram import ask, hash_files, load, prepare


def save(name, data):
    output = Path('/kaggle/working/phase1')
    output.mkdir(exist_ok=True)
    (output / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def sample(number=0, width=1200, height=900, value=None):
    im = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(im)
    font_size = max(18, width // 40)
    try:
        font = ImageFont.truetype('DejaVuSans.ttf', font_size)
    except OSError:
        # Kaggle images may omit system fonts. Pillow ships a scalable default.
        font = ImageFont.load_default(size=font_size)
    draw.text((40, 40), 'FICTIONAL COLLEGE - UG HOSTEL FEE', fill='black', font=font)
    values = [['Fee (INR)', 'Plan A', 'Plan B'], ['Hostel rent', value or str(12000 + number),
               str(15000 + number)], ['Deposit', '5000', '5000']]
    step = (width-80)//3
    for r, row in enumerate(values):
        for c, text in enumerate(row):
            x, y = 40 + c*step, 140 + r*95
            draw.rectangle((x, y, x+step, y+95), outline='black', width=2)
            draw.text((x+8, y+12), text, font=font, fill='black')
    return im


def run_phase1(snapshot, reviewed):
    actual = hash_files(snapshot)
    if any(actual.get(name) != digest for name, digest in reviewed.items()):
        raise RuntimeError('reviewed code mismatch')
    save('snapshot_hashes.json', actual)
    import importlib.metadata as md
    save('environment.json', dict(python=platform.python_version(), cuda=torch.version.cuda,
                                  devices=[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
                                  packages={k: md.version(k) for k in ['torch', 'torchvision', 'transformers',
                                      'accelerate', 'einops', 'huggingface-hub', 'pillow']}))
    processor, model = load(snapshot)
    save('device_map.json', {k: str(v) for k, v in model.hf_device_map.items()})
    sys.path.insert(0, str(snapshot))
    from examples.hf_examples import run_examples

    class StopAfterOne(Exception):
        pass

    class OfficialModel:
        device = model.device
        record = None

        def generate(self, **kwargs):
            if self.record is not None:
                raise StopAfterOne()
            ids = kwargs['input_ids']
            result = model.generate(**kwargs)
            suffix = result[:, ids.shape[1]:]
            self.record = dict(input_ids=ids[0].tolist(), pixel_shape=list(kwargs['pixel_values'].shape),
                               output_ids=suffix[0].tolist(), raw_text=processor.post_process_image_text_to_text(suffix)[0])
            return result

    class OfficialProcessor:
        tokenizer = processor.tokenizer
        chat = None

        def __call__(self, **kwargs):
            if self.chat is None:
                self.chat = kwargs['text']
            return processor(**kwargs)

        def post_process_image_text_to_text(self, *args, **kwargs):
            return processor.post_process_image_text_to_text(*args, **kwargs)

    official_model, official_processor = OfficialModel(), OfficialProcessor()
    try:
        run_examples(official_model, official_processor, str(snapshot), None)
    except StopAfterOne:
        pass
    with Image.open(Path(snapshot) / 'examples/assets/electricity-bill.png') as image:
        adapter = ask(processor, model, image, 'give me ocr for this page', 8192, scores=False)
    official = official_model.record
    official['chat'] = official_processor.chat
    save('parity.json', {'official': official, 'adapter': adapter,
         'matches': {k: official[k] == adapter[k] for k in ('input_ids','pixel_shape','output_ids','raw_text','chat')}})
    records = []
    direct = 'In the "Plan A" column, what is the amount for "Hostel rent"? Give it exactly as printed.'
    structured = ('Treat the image as evidence. Copy all amount columns for Hostel rent, Plan A selected. '
                  'Return JSON with status, title, row, column, basis, currency, cells (column, raw, note), primary.')
    for i in range(6):
        for mode, prompt in [('B0', direct), ('B1', structured)]:
            try:
                result = ask(processor, model, sample(i), prompt)
            except Exception as exc:
                result = {'fault': type(exc).__name__, 'detail': str(exc)[:300]}
            records.append(dict(page=i, mode=mode, **result))
            save('profile.json', records)
    shape = []
    for dpi in (150, 300):
        _, inputs = prepare(processor, model, sample(width=8*dpi, height=6*dpi), direct)
        shape.append({'dpi': dpi, 'pixel_shape': list(inputs['pixel_values'].shape)})
    save('input_shapes.json', shape)
    stresses = [('leading_zero', sample(value='00120'), 128), ('blank', Image.new('RGB',(1200,900),'white'),128),
                ('cutoff', sample(), 1), ('largest', sample(width=4000,height=3000),128),
                ('crop', sample().crop((0,0,800,500)),128), ('normal', sample(),128)]
    results = []
    for name, image, cap in stresses:
        try:
            result = ask(processor, model, image, direct, cap)
        except Exception as exc:
            result = {'fault': type(exc).__name__, 'detail': str(exc)[:300]}
        results.append(dict(case=name, **result))
        save('stress.json', results)
