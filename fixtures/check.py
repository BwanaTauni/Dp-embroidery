"""Проверка групповых примеров: python -m fixtures.check (stdlib only)."""
import base64, hashlib, json, sys, tempfile
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from fixtures import node_ops as ops
from src import engine, textio
from src.errors import ChevronError
def read_json(path):
    with path.open('r',encoding='utf-8',newline='\n') as file: return json.load(file)
def write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8',newline='\n') as file:
        file.write(json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n')
def groups():
    nodes={}
    for path in sorted((ROOT/'fixtures/golden/_nodes').glob('*.json')):
        data=read_json(path)
        if set(nodes)&set(data): raise AssertionError('Повтор узла в группах')
        nodes.update(data)
    return nodes
def matches(expected,actual):
    if isinstance(expected,dict):
        return isinstance(actual,dict) and all(k in actual and matches(v,actual[k])
                                                for k,v in expected.items())
    if isinstance(expected,list):
        return isinstance(actual,(list,tuple)) and len(actual)==len(expected) and all(
            matches(a,b) for a,b in zip(expected,actual))
    return actual==expected
def node_case(name,index,case,poison=False):
    label=f'{name}/{index:02d}'
    try: actual=ops.run(case['o'],case['a'])
    except Exception as exc:
        if not poison: return [f'{label}: неожиданный {type(exc).__name__}: {exc}']
        expected=case['r']
        if type(exc).__name__!=expected['type']: return [f'{label}: тип {type(exc).__name__}']
        if 'code' in expected and getattr(exc,'code',None)!=expected['code']:
            return [f'{label}: код {getattr(exc,"code",None)} != {expected["code"]}']
        return []
    if poison: return [f'{label}: ожидаемый отказ не произошёл']
    if not matches(case['e'],actual):
        return [f'{label}: ожидалось {case["e"]!r}, получено {actual!r}']
    return []
def check_nodes(nodes):
    errors=[]
    if len(nodes)!=23: errors.append(f'узлов {len(nodes)} != 23')
    for name,group in nodes.items():
        if len(group['g'])<5 or sum(bool(c.get('x')) for c in group['g'])<2:
            errors.append(f'{name}: нужно 5 хороших и 2 крайних')
        if len(group['p'])<2: errors.append(f'{name}: нужно 2 ошибочных')
        for index,case in enumerate(group['g'],1): errors+=node_case(name,index,case)
        for index,case in enumerate(group['p'],1): errors+=node_case(name,index,case,True)
    return errors
def materialize(root,nodes):
    for name,group in nodes.items():
        golden=root/'fixtures/golden'/name; poison=root/'fixtures/poison'/name
        write_json(golden/'manifest.json',{'eq':'canonical_json','contract':name})
        refusals={}
        for index,case in enumerate(group['g'],1):
            key=f'{index:02d}'
            write_json(golden/(key+'.in'),{'op':case['o'],'args':case['a']})
            write_json(golden/(key+'.out'),case['e'])
        for index,case in enumerate(group['p'],1):
            key=f'{index:02d}'; refusals[key]={'type':case['r']['type'],'msg_prefix':''}
            write_json(poison/(key+'.in'),{'op':case['o'],'args':case['a']})
        write_json(poison/'manifest.json',{'refusals':refusals})
def standard(nodes):
    from detprof import fixtures, g2_contracts
    with tempfile.TemporaryDirectory(prefix='.fixture-standard-',dir=ROOT) as directory:
        root=Path(directory); materialize(root,nodes)
        gdirs={p.name:p for p in (root/'fixtures/golden').iterdir() if p.is_dir()}
        pdirs={p.name:p for p in (root/'fixtures/poison').iterdir() if p.is_dir()}
        errors=g2_contracts.check_counts(gdirs,pdirs)
        for name in nodes:
            golden,ge=fixtures.load_golden(gdirs[name]); poison,pe=fixtures.load_poison(pdirs[name])
            if ge or pe: errors+=ge+pe
            if len(golden)!=len(nodes[name]['g']) or len(poison)!=len(nodes[name]['p']):
                errors.append(f'{name}: потеря пар при экспорте')
        return errors
def input_bytes(value):
    if value is None: return None
    data=value['data']
    if value['kind']=='base64': return base64.b64decode(''.join(data),validate=True)
    return '\n'.join(data).encode('utf-8')
def before_counts(raw):
    rgb=ops.png_info(raw)['rgb']
    return dict(Counter('#%02X%02X%02X'%tuple(rgb[i:i+3]) for i in range(0,len(rgb),3)))
def e2e_result(case,directory):
    request=dict(case['request']); raw=input_bytes(case.get('input'))
    result=engine.render(request,input_value=raw,output_dir=directory)
    files={key:Path(value).read_bytes() for key,value in result.files.items()}
    if set(p.name for p in Path(directory).iterdir())!=set(engine.FILES.values()):
        return [f'{case["id"]}: не три файла']
    if files!={'before':result.before_bytes,'after':result.after_bytes,'result':result.json_bytes}:
        return [f'{case["id"]}: файлы не совпали с результатом']
    if files['result']!=textio.canonical_json_bytes(result.result)+b'\n':
        return [f'{case["id"]}: JSON не стабилен']
    for key in ('before','after'):
        if hashlib.sha256(files[key]).hexdigest()!=result.result['sha256'][key]:
            return [f'{case["id"]}: неверный SHA-256 {key}']
    expected=dict(case['expected']); counts=expected.pop('before_counts',None)
    minimum=expected.pop('transparent_min',None)
    errors=[]
    if not matches(expected,result.result): errors.append(f'{case["id"]}: метаданные не совпали')
    if minimum is not None and result.result['transparent_pixels']<minimum:
        errors.append(f'{case["id"]}: мало прозрачных пикселей')
    if counts is not None and before_counts(files['before'])!=counts:
        errors.append(f'{case["id"]}: before.png не совпал')
    if case.get('repeat'):
        again=engine.render(request,input_value=raw,output_dir=directory,write=False)
        if (result.before_bytes,result.after_bytes,result.json_bytes)!=(
                again.before_bytes,again.after_bytes,again.json_bytes):
            errors.append(f'{case["id"]}: повтор дал другие байты')
    return errors
def e2e_poison(case,directory):
    raw=input_bytes(case.get('input')); output=directory
    if case.get('output')=='file':
        output=directory/'blocked'; output.write_bytes(b'x')
    try: engine.render(dict(case['request']),input_value=raw,output_dir=output)
    except ChevronError as exc:
        expected=case['error']
        if exc.code!=expected['code'] or exc.exit_code!=expected['exit']:
            return [f'{case["id"]}: отказ {exc.code}/{exc.exit_code}']
        return []
    except Exception as exc: return [f'{case["id"]}: неверный тип {type(exc).__name__}']
    return [f'{case["id"]}: ожидаемый отказ не произошёл']
def check_e2e():
    errors=[]; golden=poison=0
    for path in sorted((ROOT/'fixtures/golden/_e2e').glob('cases_*.json')):
        data=read_json(path)
        for case in data.get('cases',[]):
            golden+=1
            with tempfile.TemporaryDirectory(prefix='.fixture-e2e-',dir=ROOT) as directory:
                try: errors+=e2e_result(case,directory)
                except Exception as exc: errors.append(f'{case["id"]}: {type(exc).__name__}: {exc}')
        for case in data.get('poison',[]):
            poison+=1
            with tempfile.TemporaryDirectory(prefix='.fixture-poison-',dir=ROOT) as directory:
                errors+=e2e_poison(case,Path(directory))
    if golden!=7 or poison!=5: errors.append(f'E2E: {golden} хороших, {poison} ошибочных')
    return errors,golden,poison
def svg_pixel(pattern, x, y):
    shapes = {'fill':'<rect width="1" height="1" fill="red"/>',
              'aa':'<rect x=".5" width="1" height="1" fill="red"/>',
              'stroke':'<path d="M1 1 L3 1" stroke="red" stroke-width="2"/>',
              'alpha':'<rect width="1" height="1" fill="red" opacity=".5"/>'}
    sizes = {'fill':(1,1),'aa':(2,1),'stroke':(4,4),'alpha':(1,1)}
    if pattern is None: return ops.sr.rasterize_svg(None)
    w,h = sizes[pattern]
    text = f'<svg width="{w}" height="{h}">{shapes[pattern]}</svg>'
    return list(ops.sr.rasterize_svg(text).get_pixel(x,y))
def svg_rule(rule):
    text = ('<svg width="8" height="8"><path fill="red" fill-rule="'+rule+'" '
            'd="M0 0H8V8H0Z M2 2H6V6H2Z"/></svg>')
    return list(ops.sr.rasterize_svg(text).get_pixel(4,4))
def catalog_duplicate(kind):
    attr = 'CATALOG_BY_HEX' if kind == 'color' else 'CATALOG_BY_NAME'
    value = dict(getattr(ops.ca, attr))
    if kind == 'color': value.pop(next(iter(value)))
    else: value = {item.name.casefold():item for item in ops.ca.CATALOG[:-1]}
    with ops.patch.object(ops.ca, attr, value): return ops.ca.validate_catalog()
def engine_inputs():
    return [ops.png_bytes({'type':2,'rows':[[255,0,0]]}),
            ops.bmp_bytes({'bpp':24,'rows':[[ops.RED]],'top':False}),
            b'P3\n1 1\n255\n255 0 0\n',b'<svg width="1" height="1"/>']
def engine_request(): return {'version':1,'colors':1,'input':engine_inputs()[2]}
def engine_files():
    with ops.temp() as directory:
        ops.en.render(engine_request(),output_dir=directory)
        return sorted(p.name for p in Path(directory).iterdir())
def engine_output():
    with ops.temp() as directory:
        path=Path(directory)/'blocked'; path.write_bytes(b'x')
        return ops.en.render(engine_request(),output_dir=path)
def engine_style():
    base=ops.en.render(engine_request(),write=False)
    request=engine_request(); request['stitch']={'calibration':{'overrides':{'ambient':.7}}}
    changed=ops.en.render(request,write=False)
    return {'different':base.after_bytes!=changed.after_bytes,
            'ambient':changed.result['style']['ambient']}
def extra_svg(op,args):
    if op=='svg_pixel': return svg_pixel(*args)
    if op=='svg_rule': return svg_rule(args[0])
    return ops.MISSING
def extra_catalog(op,args):
    if op=='catalog_count': return len(ops.ca.CATALOG)
    if op=='catalog_name':
        value=ops.ca.get_thread(args[0]); return {'en':value.name,'ru':value.name_ru}
    if op=='catalog_repeat': return ops.ca.get_thread(args[0])==ops.ca.get_thread(args[0])
    if op=='catalog_bounds': return [ops.ca.CATALOG[0].id,ops.ca.CATALOG[-1].id]
    if op=='catalog_distance': return ops.ca.min_pairwise_distance()>=24
    if op=='catalog_duplicate': return catalog_duplicate(args[0])
    return ops.MISSING
def extra_render(op,args):
    if op=='render': return ops.render(args[0])
    if op=='render_pixel':
        return list(ops.rf.render_fill(args[0],threads=[ops.RED],style=ops.FLAT).get_pixel(0))
    if op=='render_mask':
        image=ops.rf.render_fill({'palette':[ops.RED,ops.BLUE],'labels':[0,1],'width':2,'height':1},
                             threads=[ops.RED,ops.BLUE],style=ops.FLAT,context={'mask':[1,0]})
        return [list(x) for x in image.pixels]
    if op=='render_background':
        return list(ops.rf.render_fill({'palette':[],'labels':[255],'width':1,'height':1},
                                   background='#123456').get_pixel(0))
    if op=='render_many':
        colors=ops.many(args[0])
        image=ops.rf.render_fill({'palette':colors,'labels':list(range(args[0])),
                                  'width':4,'height':4},threads=colors)
        return {'size':list(image.size),'opaque':sum(x==255 for x in image.alpha)}
    if op=='render_repeat':
        value={'palette':[ops.RED],'labels':[0],'width':1,'height':1}
        return ops.rf.render_fill(value).rgba==ops.rf.render_fill(value).rgba
    return ops.MISSING
def extra_engine(op,args):
    if op=='engine_formats':
        return [ops.en.render({'version':1,'colors':1,'input':x},write=False)
                .result['format'] for x in engine_inputs()]
    if op=='engine_files': return engine_files()
    if op=='engine_repeat':
        a=ops.en.render(engine_request(),write=False); b=ops.en.render(engine_request(),write=False)
        return ((a.before_bytes,a.after_bytes,a.json_bytes)==
                (b.before_bytes,b.after_bytes,b.json_bytes))
    if op=='engine_override':
        request={'version':1,'colors':2,'input':b'P3\n2 1\n255\n255 0 0 0 0 255\n',
                 'overrides':{'0':'T07'}}
        return ops.en.render(request,write=False).result['overrides']
    if op=='engine_style': return engine_style()
    if op=='engine_no_input': return ops.en.render({'version':1},write=False)
    if op=='engine_output': return engine_output()
    return ops.MISSING
def extra_run(op,args):
    for fn in (extra_svg,extra_catalog,extra_render,extra_engine):
        value=fn(op,args)
        if value is not ops.MISSING: return value
    raise AssertionError("Неизвестная операция: "+op)
def main():
    nodes=groups(); node_errors=check_nodes(nodes); standard_errors=standard(nodes)
    e2e_errors,golden,poison=check_e2e(); errors=node_errors+standard_errors+e2e_errors
    print(f'NODES={len(nodes)} GOLDEN={sum(len(g["g"]) for g in nodes.values())} '
          f'POISON={sum(len(g["p"]) for g in nodes.values())}')
    print(f'E2E={golden} POISON={poison} STANDARD={len(standard_errors)}')
    for error in errors: print('FAIL:',error)
    print('FIXTURES='+('OK' if not errors else f'FAIL:{len(errors)}'))
    return 0 if not errors else 1
if __name__=='__main__': raise SystemExit(main())
