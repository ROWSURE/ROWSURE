"""Compare OCR recognizers on frozen printed cell crops, including blurred items."""
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageFilter
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT/'private/tesserocr-check'))
from rowsure.amounts import campus_fee  # noqa: E402
from rowsure.witness import _engine  # noqa: E402

HINDI=['प्रवेश शुल्क','छात्रावास शुल्क','भोजन शुल्क','कुल राशि','सुरक्षा जमा','सेवा शुल्क',
       'शिक्षण शुल्क','वार्षिक शुल्क','पंजीकरण शुल्क','पुस्तकालय शुल्क','परीक्षा शुल्क','विकास शुल्क',
       'प्रयोगशाला शुल्क','खेल शुल्क','परिवहन शुल्क','प्रथम वर्ष','द्वितीय वर्ष','तृतीय वर्ष',
       'वापसी योग्य जमा','सामान्य श्रेणी']


def build_samples(directory):
    from html import escape
    directory.mkdir(parents=True,exist_ok=True)
    amounts=[]
    for i in range(100):
        n=10000+i*777
        if i<20:
            n=156055+i*1111
            raw=f'{n//100000},{(n//1000)%100:02},{n%1000:03}'
        elif i<40:
            raw=f'₹{n:,}'
        elif i<60:
            raw=f'{n:,}/-'
        elif i<80:
            raw=f'{n:,}.00'
        else:
            raw=str(n)
        amounts.append(raw)
    english=['Admission fee','Hostel rent','Mess advance','Deposit','Total amount','Plan A',
             'Plan B','Semester fee','Other students','Yearly fee']
    records=[{'raw':text,'kind':kind,'lang':lang,'blur':i%2==1}
             for kind,lang,items in [('amount','en',amounts),('heading','en',english),
                                     ('heading','hi',HINDI)] for i,text in enumerate(items)]
    html='<html><meta charset="utf-8"><style>body{margin:0;font:34px Arial,"Nirmala UI",sans-serif}.cell{width:440px;height:90px;padding:18px;box-sizing:border-box;background:white;color:black}</style>'
    html+=''.join(f'<div class="cell" id="c{i}">{escape(r["raw"])}</div>' for i,r in enumerate(records))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':460,'height':900})
        page.set_content(html)
        for i,record in enumerate(records):
            path=directory/f'{i:03}.png'
            page.locator(f'#c{i}').screenshot(path=str(path),animations='disabled')
            if record['blur']:
                with Image.open(path) as image:
                    image.filter(ImageFilter.GaussianBlur(1.3)).save(path)
            record['file']=path.name
            record['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        browser.close()
    return records


def normalize(text):
    return unicodedata.normalize('NFC',text).strip()


def compare_samples(samples, records, out, tessdata):
    import tesserocr
    tesseract={lang:tesserocr.PyTessBaseAPI(path=str(tessdata),lang=lang,
                    psm=tesserocr.PSM.SINGLE_LINE) for lang in ('eng','hin')}
    for rec in records:
        with Image.open(samples/rec['file']) as image:
            try:
                result=_engine(rec['lang'])(image.convert('RGB'),use_det=False,use_cls=False,text_score=0.)
                rec['rapidocr']=result.txts[0] if result.txts else ''
            except Exception as exc:
                rec['rapidocr']=''
                rec['rapidocr_fault']=str(exc)[:300]
            api=tesseract['hin' if rec['lang']=='hi' else 'eng']
            api.SetImage(image.convert('RGB'))
            rec['tesserocr']=api.GetUTF8Text().strip()
        (out/'items.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
    summary={}
    for engine in ('rapidocr','tesserocr'):
        amounts=[r for r in records if r['kind']=='amount']
        hindi=[r for r in records if r['lang']=='hi' and not r['blur']]
        summary[engine]={'correct_amounts':sum(campus_fee(r[engine])==campus_fee(r['raw']) for r in amounts),
                         'wrong_valid_amounts':sum(campus_fee(r[engine]) is not None and
                              campus_fee(r[engine])!=campus_fee(r['raw']) for r in amounts),
                         'exact_amounts':sum(normalize(r[engine])==r['raw'] for r in amounts),
                         'headings_exact':sum(normalize(r[engine])==r['raw'] for r in records if r['kind']=='heading'),
                         'clean_hindi_exact':sum(normalize(r[engine])==r['raw'] for r in hindi),
                         'faults':sum(engine+'_fault' in r for r in records)}
    rapid,tess=summary['rapidocr'],summary['tesserocr']
    if rapid['faults']:
        chosen='comparison_incomplete'
    elif ((tess['correct_amounts']>=rapid['correct_amounts']+5 and tess['wrong_valid_amounts']<=rapid['wrong_valid_amounts'])
          or rapid['wrong_valid_amounts']>=tess['wrong_valid_amounts']+3
          or (rapid['clean_hindi_exact']<8 and tess['clean_hindi_exact']>rapid['clean_hindi_exact'])):
        chosen='tesserocr'
    else:
        chosen='rapidocr'
    report={'platform':sys.platform,'amounts':100,'headings':30,'clean_hindi':10,
            'method':'recognition on known synthetic cell crops', 'engines':summary,'choice':chosen}
    (out/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
    for api in tesseract.values():
        api.End()


def main():
    out=ROOT/'private/phase1/ocr_comparison'
    samples=out/'samples'
    records=build_samples(samples)
    compare_samples(samples, records, out, ROOT/'private/tessdata')


if __name__=='__main__':
    main()
