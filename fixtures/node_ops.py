"""Независимые входы и операции для групповых примеров (stdlib only)."""
import struct, tempfile, zlib
from pathlib import Path
from unittest.mock import patch
from src import errors as er, params as pa, raster as ra, resample as rs, textio as ti
from src import engine as en
from src.nodes import catalog as ca, color_metric as cm, decode_bmp as db
from src.nodes import decode_png as dp, decode_ppm as pp, encode_png as ep
from src.nodes import fill_chevron as fc, fills as fi, load_image as li
from src.nodes import map_threads as mt, quantize as qu, render_fill as rf
from src.nodes import stitch as st, svg_arc as sa, svg_path as sp
from src.nodes import svg_raster as sr, svg_scene as ss
ROOT = Path(__file__).resolve().parents[1]
MISSING = object()
RED, BLUE, WHITE = (255, 0, 0), (0, 0, 255), (255, 255, 255)
FLAT = {"ambient": 1, "diffuse": 0, "sheen": 0, "fiber_amp": 0,
        "stitch_amp": 0, "puncture_k": 0}
SIMPLE = {"ambient": .5, "diffuse": .5, "sheen": 0, "fiber_amp": 0,
          "stitch_amp": 0, "puncture_k": .35}
def chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))
def paeth(a, b, c):
    p = a + b - c
    return min((a, b, c), key=lambda value: abs(p - value))
def filter_row(row, prev, bpp, kind):
    out = bytearray()
    for i, value in enumerate(row):
        left = row[i-bpp] if i >= bpp else 0
        up = prev[i] if prev else 0
        corner = prev[i-bpp] if prev and i >= bpp else 0
        predictor = (0, left, up, (left+up)//2, paeth(left, up, corner))[kind]
        out.append((value-predictor) & 255)
    return bytes(out)
def png_bytes(spec):
    rows = [bytes(row) for row in spec['rows']]
    kind = spec['type']
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[kind]
    width = len(rows[0]) // bpp
    filters = spec.get('filters', [0] * len(rows))
    raw, prev = bytearray(), b''
    for row, mode in zip(rows, filters):
        raw.extend(bytes([mode]) + filter_row(row, prev, bpp, mode))
        prev = row
    header = struct.pack('>IIBBBBB', width, len(rows), 8, kind, 0, 0, 0)
    out = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
    if 'palette' in spec:
        out += chunk(b'PLTE', bytes(c for rgb in spec['palette'] for c in rgb))
    return out + chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b'')
def bmp_bytes(spec):
    rows, bpp = spec['rows'], spec['bpp']
    width, height = len(rows[0]), len(rows)
    palette = spec.get('palette', [])
    table = b''.join(bytes((b, g, r, 0)) for r, g, b in palette)
    stride = (width*bpp+31)//32*4
    data = bytearray()
    for row in (rows if spec.get('top') else rows[::-1]):
        if bpp == 8:
            data.extend(row)
        else:
            for pixel in row:
                data.extend((pixel[2], pixel[1], pixel[0]))
                if bpp == 32: data.append(pixel[3])
        data.extend(b'\0'*(stride-width*(bpp//8)))
    offset = 54 + len(table)
    header = struct.pack('<2sIHHI', b'BM', offset+len(data), 0, 0, offset)
    dib = struct.pack('<IiiHHIIiiII', 40, width, -height if spec.get('top') else height,
                      1, bpp, 0, len(data), 0, 0, len(palette), 0)
    return header + dib + table + data
def decode(value):
    if not isinstance(value, dict): return value
    if 'text' in value: return value['text'].encode('utf-8')
    if 'hex' in value: return bytes.fromhex(value['hex'])
    if 'svg' in value:
        text = value['svg']
        return (''.join(text) if isinstance(text, list) else text).encode('utf-8')
    if 'png' in value: return png_bytes(value['png'])
    if 'bmp' in value: return bmp_bytes(value['bmp'])
    return value
def raster(width, height, pixels):
    flat = [channel for pixel in pixels for channel in pixel]
    if len(pixels) != width*height and pixels:
        return ra.Raster(width, height, rgba=flat)
    if pixels and any(len(pixel) == 4 for pixel in pixels):
        flat=[c for p in pixels for c in (p if len(p)==4 else p+[255])]
        return ra.Raster(width, height, rgba=flat)
    return ra.Raster(width, height, rgb=flat) if pixels else ra.Raster(width, height)
def view(image):
    return {'size': list(image.size), 'rgb': list(image.rgb), 'alpha': list(image.alpha),
            'rgba': list(image.rgba)}
def png_info(raw):
    pos, data, header, filters = 8, bytearray(), None, []
    while pos < len(raw):
        size = struct.unpack_from('>I', raw, pos)[0]
        kind = raw[pos+4:pos+8]
        payload = raw[pos+8:pos+8+size]
        crc = struct.unpack_from('>I', raw, pos+8+size)[0]
        assert crc == zlib.crc32(kind+payload) & 0xffffffff
        if kind == b'IHDR': header = struct.unpack('>IIBBBBB', payload)
        if kind == b'IDAT': data.extend(payload)
        pos += size+12
    width, height, _, color_type = header[:4]
    raw = zlib.decompress(data)
    rgb = bytearray()
    for y in range(height):
        start = y*(width*3+1)
        filters.append(raw[start])
        rgb.extend(raw[start+1:start+1+width*3])
    return {'size':[width,height], 'rgb':list(rgb), 'type':color_type, 'filters':filters}
def temp(): return tempfile.TemporaryDirectory(prefix='.fixture-', dir=ROOT)
def text_round(value):
    with temp() as directory:
        path = Path(directory)/'text'; ti.write_text(path, value); return ti.read_text(path)
def text_bad(value):
    with temp() as directory:
        path = Path(directory)/'bad'; path.write_bytes(bytes.fromhex(value))
        return ti.read_text(path)
def json_bad(value):
    with temp() as directory:
        path = Path(directory)/'bad'; ti.write_text(path, value); return ti.read_json(path)
def png_filters():
    rows = [[i*20,i,255-i,i*20+1,i+1,254-i] for i in range(5)]
    image = dp.decode_png(png_bytes({'type':2,'rows':rows,'filters':list(range(5))}))
    return {'size':list(image.size),'first':list(image.rgb[:3]),'last':list(image.rgb[-6:-3])}
def png_bad(kind):
    header = struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)
    raw = b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)
    raw += chunk(b'IDAT', b'bad' if kind == 'zlib' else zlib.compress(b'\0\xff\0\0'))
    raw += chunk(b'IEND',b'')
    if kind == 'crc': raw = raw[:-1]+bytes([raw[-1]^1])
    return dp.decode_png(raw)
def quantized(width,height,pixels,count):
    result = qu.quantize(raster(width,height,pixels),count)
    return {'palette':[list(x) for x in result.palette], 'labels':list(result.labels),
            'counts':list(result.counts), 'transparent':result.transparent_count,
            'count':result.color_count}
def many(count): return [(i*16,i*16,i*16) for i in range(count)]
def mapping(palette, overrides=None):
    value = mt.map_threads(palette,overrides)
    return {'ids':list(value.ids),'overrides':{str(k):v.id for k,v in value.overrides.items()},
            'count':len(value),'unique':len(set(value.ids))}
def scene(value): return ss.parse_svg(decode(value))
def arc(args):
    value = sa.arc_to_cubics(*args)
    if args[2] == 0 or args[3] == 0: return [list(x) for x in value]
    return {'end':[round(x,6) for x in value[-1][-2:]],'nonempty':bool(value)}
def arc_compare():
    a=sa.arc_to_cubics(0,0,2,2,0,0,1,2,0); b=sa.arc_to_cubics(0,0,2,2,0,1,1,2,0)
    c=sa.arc_to_cubics(0,0,2,2,0,0,0,2,0)
    return {'large_gt':len(b)>len(a),'sweep_diff':a!=c}
def chevron(x,y,context=None):
    value=fc.DEFAULT_FILL.sample(x,y,context)
    return list(value) if value is not None else None
def render(value):
    value=dict(value); fill=value.pop('fill','chevron_satin')
    return view(rf.render_fill(value,fill=fill))
def run(op,args):
    if op.startswith(('svg_pixel','svg_rule','catalog','render','engine')):
        from fixtures.check import extra_run
        return extra_run(op,args)
    for fn in (run_a,run_b,run_c):
        value=fn(op,args)
        if value is not MISSING: return value
    raise AssertionError('Неизвестная операция: '+op)
def run_a(op,args):
    if op=='exit': return er.EXIT_CODES[args[0]]
    if op=='message': return er.error_message(args[0])
    if op=='error_code': return er.ChevronError(code=args[0])
    if op=='error_empty': return er.ChevronError(message='')
    if op=='text_round': return text_round(args[0])
    if op=='json': return ti.dumps_json(args[0])
    if op=='six': return ti.dumps_json(args[0])
    if op=='text_repeat': return ti.dumps_json(args[0])==ti.dumps_json(args[0])
    if op=='utf8': return text_round(args[0]).encode('utf-8').hex()
    if op=='text_bad': return text_bad(args[0])
    if op=='json_bad': return json_bad(args[0])
    if op=='raster': return view(raster(*args))
    if op=='mask': return list(raster(*args).mask())
    if op=='digest': return raster(*args).digest()
    if op=='layout': return list(rs.compute_layout(*args))
    if op=='resize':
        return view(rs.resample(raster(args[0],args[1],args[4]),args[2],args[3],args[5]))
    if op=='png': return view(dp.decode_png(decode(args[0])))
    if op=='png_filters': return png_filters()
    if op=='png_repeat':
        raw=decode(args[0]); return dp.decode_png(raw).rgba==dp.decode_png(raw).rgba
    if op in ('png_crc','png_zlib'): return png_bad(op[4:])
    if op=='bmp': return view(db.decode_bmp(decode(args[0])))
    if op=='ppm': return view(pp.decode_ppm(decode(args[0])))
    if op=='ppm16':
        raw=b'P6\n1 1\n65535\n'+struct.pack('>HHH',65535,0,32768)
        return view(pp.decode_ppm(raw))
    if op=='ppm_repeat':
        raw=decode(args[0]); return pp.decode_ppm(raw).rgba==pp.decode_ppm(raw).rgba
    if op=='encode': return png_info(ep.encode_rgb(*args))
    if op=='encode_repeat': return ep.encode_rgb(*args)==ep.encode_rgb(*args)
    if op=='encode_alpha': return png_info(ep.encode_png(raster(*args)))
    if op=='load': return view(li.load_image(decode(args[0])))
    if op=='path': return [[x.command,list(x.args)] for x in sp.parse_path(args[0])]
    if op=='arc': return arc(args)
    if op=='arc_compare': return arc_compare()
    if op=='scene': return scene(args[0])
    if op=='scene_tags': return [x.tag for x in scene(args[0]).shapes]
    return MISSING
def run_b(op,args):
    if op=='scene_fill': return scene(args[0]).shapes[0].style['fill']
    if op=='scene_transform': return list(scene(args[0]).shapes[0].transform)
    if op=='scene_nested':
        style=scene(args[0]).shapes[0].style
        return {'fill':style['fill'],'opacity':float(style['opacity'])}
    if op=='rgb15': return cm.rgb15(args[0])
    if op=='unpack15': return list(cm.unpack15(args[0]))
    if op=='metric_symmetry': return cm.redmean(RED,BLUE)==cm.redmean(BLUE,RED)
    if op=='metric_zero': return cm.redmean(RED,RED)
    if op=='metric_order': return cm.redmean((0,0,0),WHITE)>cm.redmean((0,0,0),(1,1,1))
    if op=='quantize': return quantized(*args)
    if op=='quantize_many': return quantized(args[0],1,many(args[0]),args[0])
    if op=='quantize_repeat': return quantized(*args)==quantized(*args)
    if op=='params': return pa.parse_request(args[0])
    if op=='params_calibration':
        return pa.parse_request({'version':1,'stitch':{'style':{'ambient':args[0]},
                              'calibration':{'overrides':{'ambient':args[1]}}}})
    if op=='map': return mapping(*args)
    if op=='map_repeat': return mapping(args[0])==mapping(args[0])
    if op=='map_many': return mapping(many(args[0]))
    if op=='stitch': return list(st.shade(fi.Sample(args[0],args[1],0,0),WHITE,SIMPLE))
    if op=='grain_repeat': return st.grain(*args)==st.grain(*args)
    if op=='stitch_tables':
        tables=st.build_tables(); return {'lengths':[len(x) for x in tables],
          'taper':[tables[0][0],tables[0][-1]],'hole':[round(tables[1][0],6),tables[1][-1]],
          'shine':[tables[2][0],tables[2][-1]]}
    if op=='stitch_repeat':
        sample=fi.Sample(0,1,3,7); return st.shade(sample,RED)==st.shade(sample,RED)
    if op=='stitch_angle': return st.StitchKernel(angle=args[0])
    if op=='stitch_width': return st.StitchKernel(width=args[0])
    if op=='sample': return list(fi.Sample(*args[0]))
    if op=='fills_register': return fi.register(args[0],lambda x,y,c:fi.Sample(0,0,1,2)) is not None
    if op=='fills_find': return fi.get(args[0]) is not None
    if op=='fills_repeat': return fi.sample(args[0],0,0)==fi.sample(args[0],0,0)
    return MISSING
def run_c(op,args):
    if op=='fills_names': return 'chevron_satin' in fi.names()
    if op=='chevron': return chevron(*args)
    if op=='chevron_angle':
        a=chevron(1,1,{'angle':0}); b=chevron(1,1,{'angle':360})
        return [round(x,6) for x in a]==[round(x,6) for x in b]
    if op=='chevron_step': return {'u4':chevron(0,1,{'step':4})[0],'u8':chevron(0,1,{'step':8})[0]}
    if op=='chevron_rows': return {'row0':chevron(0,0)[0],'row1':chevron(0,4)[0]}
    if op=='chevron_repeat': return chevron(1,1)==chevron(1,1)
    return MISSING
