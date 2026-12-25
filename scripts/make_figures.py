"""Render presentation figures from saved public evidence, without GPU access."""
import csv
import json
from pathlib import Path

import matplotlib
from PIL import Image, ImageDraw, ImageFont

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / 'release'
OUT = R / 'figures'
OUT.mkdir(exist_ok=True)
INK, TEAL, RED, GREY, BLUE = '#132d46', '#007463', '#b33829', '#54677b', '#345cb2'


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open(encoding='utf8') as stream:
        return list(csv.DictReader(stream))


counts = read(R / 'post_freeze/trust_signals/summary.json')['counts']
cases = read(R / 'post_freeze/notice_check/results.json')['cases']
traces = {(r['id'], r['arm']): r for r in rows(R / 'phase4/traces.csv')}
pages = {i['request']['request_id']: i for i in read(R / 'replay/phase4/blind-replay-input.json')}
arms = ['B0', 'B1', 'O', 'S', 'ask_twice']
names = ['Direct', 'Structured', 'OCR', 'RowSure', 'Ask twice']


def text(x, y, value, size=34, color=INK, bold=False):
    font = ImageFont.truetype(matplotlib.get_data_path() + '/fonts/ttf/DejaVuSans' +
                              ('-Bold' if bold else '') + '.ttf', size)
    assert size >= 24 and x + draw.textlength(str(value), font=font) <= 1910, value
    draw.text((x, y), str(value), fill=color, font=font)


def start(tag, title):
    global canvas, draw
    canvas = Image.new('RGB', (1920, 1080), 'white')
    draw = ImageDraw.Draw(canvas)
    text(72, 46, 'ROWSURE    /    ' + tag, 28, TEAL, True)
    text(70, 112, title, 52, INK, True)
    draw.line((72, 210, 1848, 210), fill='#cbd9df', width=3)


def finish(name, note):
    text(72, 993, note, 28, GREY)
    path = OUT / (name + '.png')
    canvas.save(path, optimize=True)
    assert path.stat().st_size < 500000
    print(path.name, path.stat().st_size)


def snapshot(path, width, box=None, circle=False, crop=None):
    im = Image.open(path).convert('RGB')
    if crop:
        im = im.crop(crop)
    scale = width / im.width
    im = im.resize((width, round(im.height * scale)), Image.Resampling.LANCZOS)
    canvas.paste(im, (72, 265))
    if box:
        coords = [72 + box['x0']*scale, 265 + box['y0']*scale,
                  72 + box['x1']*scale, 265 + box['y1']*scale]
        if circle:
            draw.ellipse([v + d for v,d in zip(coords, [-18,-17,18,17])], outline=RED, width=6)
        else:
            draw.rectangle(coords, outline=TEAL, width=6)


def proof(lines):
    for j, (label, value, color) in enumerate(lines):
        text(1160, 288+j*207, label, 28, GREY, True)
        text(1160, 343+j*207, value, 39, color, True)


uid = '614bbe1ac3cc8fcc7a91'
pilot = next(i for i in read(R / 'replay/pilot/blind-replay-input.json') if i['request']['request_id'] == uid)
hero = next(r for r in rows(R / 'post_freeze/trust_signals/errors.csv') if r['id'] == uid)
start('DEVELOPMENT   /   SYNTHETIC', 'This row is not on the page. Patram answered anyway.')
snapshot(R / 'replay/pilot/pages' / (uid+'.png'), 1040, crop=(0,0,1400,620))
q = pilot['request']
proof([('REQUEST', q['row']+'  /  '+q['column'], INK),
       ('STRUCTURED PATRAM', pilot['reads'][hero['arm']]['primary'], RED),
       ('ROWSURE', hero['s_status']+' / '+hero['s_reason'], TEAL)])
finish('V1_hero', 'The printed row is “Seat rental”. This exact-label test asks for “Seat rent”.    /    '+uid)

for uid, crop in [('eval-1-1-clean', False), ('eval-7-1-hard', True)]:
    page = pages[uid]
    row = traces[uid,'S']
    value = traces[uid,'B1']['value']
    if crop:
        box = next(w['bbox'] for w in page['witness']['words'] if w['raw_text'] == value)
    else:
        box = next(c['bbox'] for c in page['witness']['cells'] if c['raw']==value)
        assert row['source_ok']=='True'
    start('SYNTHETIC   /   PHASE 4', 'We marked this as unanswerable. You can still read it' if crop
          else 'A verified answer has a physical address')
    snapshot(R / 'replay/phase4/pages' / (uid+'.png'), 810, box, crop)
    proof([('STRUCTURED PATRAM',value,INK), ('ROWSURE',row['status'],TEAL),
           ('AUDIT' if crop else 'PAGE / TABLE / ROW / COLUMN',
            'Readable amount' if crop else row['sources'],RED if crop else INK)])
    finish('V7_withdrawn_crops' if crop else 'V6_verified_address',
           f"{counts['phase4']['B1']['wrong']} crop labels disputed. The claimed gain is withdrawn." if crop
           else f"Pixel bounds    ({box['x0']:g}, {box['y0']:g}) to ({box['x1']:g}, {box['y1']:g})")

case = cases[0]
start('SYNTHETIC   /   POST-FREEZE CODE TEST', 'The amount matches. The notice is wrong.')
snapshot(R / 'post_freeze/notice_check/caption.png', 1000)
proof([('REQUEST',case['request'],INK), ('FROZEN S',case['S']['status']+'   '+case['S']['value'],RED),
       ('ROWSURE+N   /   CANDIDATE',case['candidate']['status'],TEAL)])
finish('V11_known_limit','Injected reader record and local OCR. No Patram inference.   /   '+case['candidate']['reasons'][0])

start('DEVELOPMENT   /   SYNTHETIC + REAL NOTICES', 'Two readers, one address, or a person decides')
for x,y,w,label,sub,color in [
        (70,480,290,'Page','+ request',INK),(470,310,495,'Patram 1.5','Proposed amount',BLUE),
        (470,650,495,'Independent OCR','Words and geometry',BLUE),
        (1060,480,335,'Fixed rules','Bind and verify',INK),
        (1490,275,360,'ACCEPT','With address',TEAL),
        (1490,480,360,'REVIEW','Person decides',RED),
        (1490,685,360,'ABSTAIN','Verified absence',GREY)]:
    draw.rounded_rectangle((x,y,x+w,y+165),20,fill=color)
    text(x+23,y+32,label,34,'white',True)
    text(x+23,y+89,sub,29,'white')
for left,right,src,dst in [(360,470,562,392),(360,470,562,732),(965,1060,392,562),
                           (965,1060,732,562)]+[(1395,1490,562,y) for y in (357,562,767)]:
    mid=(left+right)//2
    draw.line([(left,src),(mid,src),(mid,dst),(right-5,dst)],fill=GREY,width=5)
    draw.polygon([(right,dst),(right-18,dst-10),(right-18,dst+10)],fill=GREY)
finish('flow_architecture','Only ACCEPT returns an amount. REVIEW and ABSTAIN withhold it.')

start('DEVELOPMENT   /   REAL NOTICES', 'Where the real-notice requests stopped')
labels=read(ROOT / 'artifacts/phase3/calibration/calibration_adjudicated_labels.json')
no=sum(not r['answerable'] for r in labels)
common=sum(r['answerable'] and r['mode']=='common' for r in labels)
single=len(labels)-no-common
accepted=counts['calibration']['S']['right']
text(74,245,f'{len(labels)} requests     /     {no} unanswerable     /     {common} common mode off     /     {single} single lookups',36)
text(74,326,f'{accepted} accepted, {single-accepted} missed among single lookups',36,TEAL,True)
reasons=[r for r in rows(ROOT/'artifacts/phase3/calibration-review-reasons.csv') if r['arm']=='S' and r['allow_common']=='False']
for j,r in enumerate(reasons):
    n=int(r['count'])
    top=432+74*j
    text(74,top+5,r['reason'],28)
    draw.rectangle((525,top,525+36*n,top+52),fill=BLUE)
    text(532,top+8,n,27,'white',True)
finish('V4_calibration_reasons',f"First reason across all {counts['calibration']['S']['review']} reviews, including unanswerable and common requests.")

faults=read(R/'phase4/injected-faults.json')
keys=['neighbour_column','neighbour_row','digit_flip','wrong_unit_or_period','drop_col_patram']
start('SYNTHETIC   /   INJECTED SOFTWARE TESTS', 'Which injected faults trigger review?')
for j,k in enumerate(['Fault']+['S','U','I','F']):
    text([85,840,1100,1360,1620][j],260,k,36,INK,True)
for j,k in enumerate(keys):
    y=350+115*j
    text(85,y+15,['Neighbour column','Neighbour row','Digit flip','Wrong unit or period','Dropped non-target column'][j],34)
    for x,a in zip([800,1060,1320,1580],['S','U','I','F']):
        m=faults[k][a]
        draw.rounded_rectangle((x,y,x+220,y+80),12,fill=RED if m['ACCEPT'] else TEAL)
        text(x+44,y+14,f"{m['REVIEW']} / {sum(m.values())}",36,'white',True)
held=sum(faults[k]['S']['REVIEW'] for k in keys[:-1])
drop=faults[keys[-1]]['S']
finish('V5_fault_suite',f"Reviews per test. S held {held}/{sum(sum(faults[k]['S'].values()) for k in keys[:-1])} targeted faults and accepted {drop['ACCEPT']}/{sum(drop.values())} dropped non-target columns.")

sets = [('pilot','DEVELOPMENT   /   SYNTHETIC'), ('calibration','DEVELOPMENT   /   REAL NOTICES'),
        ('phase4','PHASE 4   /   SYNTHETIC')]
start('DEVELOPMENT + PHASE 4','What each system released or withheld')
for j,(label,color) in enumerate(zip(['Right','Wrong','Review','Abstain','Hatched = disputed'],[TEAL,RED,GREY,BLUE,RED])):
    text(80+330*j,226,label,28,color,True)
for j,(split,label) in enumerate(sets):
    total=sum(counts[split]['S'].values())
    top=285+235*j
    text(75,top,f'{label}    /    {total} requests',26,INK,True)
    for k,(arm,name) in enumerate(zip(arms,names)):
        y=top+39+37*k
        text(75,y,name,24)
        x=305
        for key,color in zip(['right','wrong','review','abstain'],[TEAL,RED,GREY,BLUE]):
            n=counts[split][arm].get(key,0)
            if not n:
                continue
            width=n*1530/total
            draw.rectangle((x,y,x+width,y+33),fill=color)
            if split=='phase4' and key=='wrong':
                for pos in range(0,int(width)-12,10):
                    draw.line((x+pos,y+33,x+pos+12,y),fill='#df857a',width=3)
            text(x+width/2-len(str(n))*8,y,n,24,'white',True)
            x+=width
finish('V2_three_sets','Each bar starts at zero and spans its full set. Counts use the original sealed scoring.')

plt.rcParams.update({'font.size':19,'text.color':INK,'axes.labelcolor':INK})
fig,axes=plt.subplots(1,3,figsize=(19.2,10.8),dpi=100)
fig.subplots_adjust(left=.075,right=.97,wspace=.25,top=.69,bottom=.25)
fig.text(.055,.91,'ROWSURE    /    DEVELOPMENT + PHASE 4',color=TEAL,weight='bold')
fig.text(.055,.82,'Review share and wrong releases',weight='bold',size=36)
for ax,(split,label) in zip(axes,sets):
    ax.set_title(label.replace('   /   ','\n'),fontsize=19,weight='bold',pad=18)
    ax.set_xlim(0,100)
    ax.set_ylim(0,12)
    ax.grid(color='#e7ebef')
    ax.spines[['top','right']].set_visible(False)
    for arm,color,marker in zip(arms,[BLUE,RED,GREY,TEAL,'#9b48aa'],['o','s','^','D','x']):
        m=counts[split][arm]
        n=sum(m.values())
        ax.scatter(m['review']*100/n,m.get('wrong',0)*100/n,s=320 if arm=='B0' else 190,
                   color=color,marker=marker,label=arm,clip_on=False,zorder=4)
axes[0].set_ylabel('Wrong releases per 100 requests')
fig.text(.5,.16,'Sent to review (%)',ha='center')
fig.legend(axes[0].collections,names,loc='lower center',bbox_to_anchor=(.5,.065),ncol=5,frameon=False)
fig.text(.06,.035,'Phase 4 direct and ask-twice overlap. All Phase 4 wrong releases are disputed crops.',fontsize=18)
fig.savefig(OUT/'V3_tradeoff.png')
plt.close(fig)
