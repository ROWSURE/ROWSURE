import io
from pathlib import Path

from PIL import Image

from rowsure.contracts import Fault, Page
from rowsure.ingest import render


def bytes_image(size=(300, 100), orientation=None):
    out=io.BytesIO()
    source=Image.new('RGB',size,'white')
    if orientation:
        exif=source.getexif()
        exif[274]=orientation
        source.save(out, format='JPEG', exif=exif)
    else:
        source.save(out, format='PNG')
    return out.getvalue()


def test_hash_repeat_and_rotation(tmp_path):
    data=bytes_image(orientation=6)
    first=render(data,0,output_dir=tmp_path)
    second=render(data,0,output_dir=tmp_path)
    assert isinstance(first, Page) and first.page_hash == second.page_hash
    assert (first.width, first.height)==(100,300)
    assert first.transform == [0.,1.,-1.,0.,100.,0.]


def test_bad_inputs(tmp_path):
    for data in (b'bad', b'\x89PNG\r\n\x1a\ncorrupt', b'x'*(10*1024*1024+1),
                 bytes_image((4000,4000))):
        assert isinstance(render(data,0,output_dir=tmp_path),Fault)


def test_multi_page(tmp_path):
    out=io.BytesIO()
    image=Image.new('RGB', (100,100), 'white')
    image.save(out,format='PDF',save_all=True,append_images=[image])
    assert isinstance(render(out.getvalue(),1,output_dir=tmp_path),Page)
    assert isinstance(render(out.getvalue(),2,output_dir=tmp_path),Fault)


def test_clipped_image_keeps_visible_extent(tmp_path):
    out=io.BytesIO()
    Image.new('RGB',(300,150),'white').crop((0,0,199,150)).save(out,format='PNG')
    page=render(out.getvalue(),0,output_dir=tmp_path)
    assert isinstance(page,Page) and (page.width,page.height)==(199,150)


def test_encrypted_pdfs_rejected(tmp_path):
    for name in ('encrypted-locked.pdf','encrypted-empty-password.pdf'):
        data=(Path(__file__).resolve().parents[2]/'fixtures'/name).read_bytes()
        result=render(data,0,output_dir=tmp_path)
        assert isinstance(result,Fault) and result.code=='DECODE_FAULT'
