"""Use the same fixed rules for screen monitoring, single reads and image files."""
from dataclasses import replace
from .ocr import parse
from .fixed import canonicalize, problems, title, NAMES, CATEGORY_BADGE_READINGS


def parse_fixed(lines,image=None):
    scan=parse(lines,lambda n:NAMES.get(title(n),''),image=image)
    for item in scan.items:
        idx=1 if item.screen_side=='right' else 0
        info=scan.diagnostics['columns'][idx]
        raw=info['original_name']
        conflict=bool(info.get('category_conflict'))
        corrections=canonicalize(item,conflict=conflict,suggestions=True)
        if raw!=item.name and not conflict:
            corrections.insert(0,raw+' → '+item.name)
        # Only a reviewed alias can waive the legacy correction warning.
        exact=title(raw,item.category)==item.name and NAMES.get(item.name)==item.category
        if exact and not conflict:
            item.warnings=[w for w in item.warnings if not w.startswith(
                ('名稱字樣依內建對照補正','依部分名稱對照','擺放類別未讀到'))]
            badge=info.get('raw_category_badge','')
            if CATEGORY_BADGE_READINGS.get(badge)==item.category:
                item.warnings=[w for w in item.warnings if not w.startswith('類別字樣可能誤讀')]
                corrections.append(badge+' → '+item.category)
        if any('未揭示' in w for w in item.warnings):
            item.warnings=[w for w in item.warnings if not (w.startswith('屬性缺少可讀數值：属性待揭示') or w.startswith('鑑定底色與詞條數不符'))]
        if raw in ('双头璃虎金饰','双头螨虎金饰') or item.name=='双头螭虎金饰':
            item.warnings.append('雙頭螭虎金飾為暫定字形，請核對遊戲原字。')
        issues=problems(item)
        if not issues:
            item.warnings=[w for w in item.warnings if not w.startswith('鑑定詞條或單位不在固定清單')]
        else:
            item.complete=False
            item.warnings[:0]=['未寫入，請重擷取或補正：'+'、'.join(issues)]
        if corrections:
            info['corrections']=list(dict.fromkeys(corrections))
        item.warnings=list(dict.fromkeys(item.warnings))
    if scan.mode=='compare' and len({i.category for i in scan.items if i.category})>1:
        for i in scan.items:
            if not any('類別不一致' in w for w in i.warnings):
                i.warnings.append('替換兩側類別不一致，請核對。')
    return scan


def rank(scan):
    valid=[i for i in scan.items if not problems(i)]
    return (len(valid),sum(i.complete for i in valid),sum(not i.warnings for i in valid),
            sum(len(i.stats) for i in valid),len(scan.items),-sum(len(i.warnings) for i in scan.items),
            sum(i.confidence for i in valid))


def disagree(first,second):
    if not first.items or not second.items:return False
    if first.mode!=second.mode or len(first.items)!=len(second.items):return True
    for a,b in zip(first.items,second.items):
        if any(x and y and x!=y for x,y in ((a.power,b.power),(a.quality,b.quality),
                (a.level,b.level),(a.category,b.category),(a.screen_side,b.screen_side))):return True
        if a.name in NAMES and b.name in NAMES and a.name!=b.name:return True
        if any('不一致' in w for w in a.warnings+b.warnings):return True
        if any('未揭示' in w for w in a.warnings)!=any('未揭示' in w for w in b.warnings):return True
        rows=lambda i:[(x.value,x.unit) for x in i.stats]
        if rows(a)!=rows(b):return True
        if not problems(a) and not problems(b) and a.fingerprint()!=b.fingerprint():return True
    return False


def recognize_panel(engine,image,enhance=True):
    lines=engine.recognize(image)
    first=parse_fixed(lines,image)
    first.diagnostics['ocr_pass']='原圖'
    if not enhance or first.mode in ('blocked','overview'):return first
    small=bool(lines) and max(image.size)<=1050 and min(image.size)<460
    if not (small or not first.items or any(i.warnings or not i.complete for i in first.items)):
        return first
    from PIL import Image, ImageFilter
    factor=min(2.25,1800/max(image.size))
    if factor<1.12:return first
    w,h=image.size
    scaled=image.convert('RGB').resize((round(w*factor),round(h*factor)),Image.Resampling.LANCZOS)
    scaled=scaled.filter(ImageFilter.UnsharpMask(radius=1.1,percent=85,threshold=4))
    sx,sy=scaled.width/w,scaled.height/h
    again=[replace(l,left=l.left/sx,right=l.right/sx,top=l.top/sy,bottom=l.bottom/sy)
           for l in engine.recognize(scaled)]
    second=parse_fixed(again,image)
    if second.mode=='blocked':return second
    # Never synthesize a card by mixing the values of the two reads.
    result=second if rank(second)>rank(first) else first
    if len(result.items)<max(len(first.items),len(second.items)):
        result=max((first,second),key=lambda scan:len(scan.items))
    result.diagnostics['ocr_pass']='放大重讀' if result is second else '原圖優先（已重讀）'
    result.diagnostics['scale']=round(factor,2)
    if disagree(first,second):
        result.diagnostics['conflict']=True
        result.text='【原圖】\n'+first.text+'\n【放大】\n'+second.text
        for item in result.items:
            item.warnings.insert(0,'原圖與放大結果有衝突或缺漏，請核對後再確認。')
            item.complete=False
    return result


def signature(scan):
    # The persistent fingerprint deliberately ignores names. Monitoring must not.
    return '|'.join(i.screen_side+':'+i.name+':'+i.fingerprint()+':'+str(bool(i.warnings))
                    for i in scan.items)
