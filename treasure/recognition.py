"""Use the same fixed rules for screen monitoring, single reads and image files."""
from dataclasses import replace
from .ocr import parse
from .replacement import recover_columns
from .lexicon import SHI_YOU_READINGS
from .fixed import canonicalize, problems, title, NAMES, CATEGORY_BADGE_READINGS


def parse_fixed(lines,image=None):
    def decode(source):
        return parse(source,lambda n:NAMES.get(title(n),''),image=image)
    scan=decode(lines)
    if scan.mode not in ('blocked','appraisal','compare'):
        layout=recover_columns(lines)
        if layout:
            rebuilt,headings,center=layout
            recovered=decode(rebuilt)
            if recovered.mode=='compare':
                recovered.text=scan.text
                recovered.diagnostics['column_recovery']={'headings':headings,'divider':round(center,1)}
                scan=recovered
        elif any(l.text=='替换藏品' and any(m.text.startswith(('普通','精良','稀有','史诗','传奇'))
                     and m.y>l.y for m in lines) for l in lines):
            # Never present a mixed single-column result as the equipped card.
            scan.items=[]
            scan.mode='none'
            scan.diagnostics['incomplete_comparison']=True
            scan.messages=['替換頁未能分開兩欄，請框入標題、兩側名稱、戰力和完整屬性。']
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
    if scan.mode=='compare' and not any(i.screen_side=='right' for i in scan.items):
        scan.messages.insert(0,'右側未讀到，請重新擷取完整替換面板。')
        for item in scan.items:item.warnings.append(scan.messages[0])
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


def corroborate(a,b,ai,bi,mode):
    """Only waive the generic confidence warning for verified weak glyphs."""
    weak='部分文字不清楚，請核對'
    if not a.complete or not b.complete or not a.power or problems(a) or problems(b):return
    if a.name!=b.name or a.fingerprint()!=b.fingerprint():return
    if any(w!=weak for w in a.warnings+b.warnings):return
    if min(ai.get('essential_confidence',0),bi.get('essential_confidence',0))<.90:return
    if mode=='appraisal':
        if a.name!='师酉簋':return
        if not all(info['original_name'] in SHI_YOU_READINGS|{'师酉簋'}
                   and info.get('title_confidence',0)>=.70 for info in (ai,bi)):return
    elif mode=='compare':
        if not (ai.get('weak_suffix') or bi.get('weak_suffix')):return
        if any(st.name!=st.raw for item in (a,b) for st in item.stats):return
    else:return
    for item,info in ((a,ai),(b,bi)):
        if weak in item.warnings:
            item.warnings.remove(weak)
            info['corroborated']=True


def conflicts(scan,item):
    diag=getattr(scan,'diagnostics',{})
    if 'conflicting_sides' in diag:return item.screen_side in diag['conflicting_sides']
    return bool(diag.get('conflict'))


def combine(first,second,factor):
    # Select a whole card at a time. A disagreement on the equipped item
    # must never block the independent, matching candidate on the right.
    if second.mode=='blocked':return second
    if first.mode=='compare' and second.mode=='compare':
        picked=[];columns=[];bad=[];sources={}
        for index,side in enumerate(('left','right')):
            choices=[(r,i) for r in (first,second) for i in r.items if i.screen_side==side]
            if not choices:
                columns.append(first.diagnostics['columns'][index])
                continue
            if len(choices)==2:
                a,b=[i for r,i in choices]
                if disagree(replace(first,items=[a]),replace(second,items=[b])):
                    bad.append(side)
                else:
                    corroborate(a,b,first.diagnostics['columns'][index],
                                second.diagnostics['columns'][index],'compare')
            src,item=max(choices,key=lambda pair:rank(replace(pair[0],items=[pair[1]])))
            if side in bad:
                item.complete=False
                item.warnings.insert(0,'此側原圖與放大結果有衝突，請重擷取或補正。')
            sources[side]='原圖' if src is first else '放大'
            picked.append(item);columns.append(src.diagnostics['columns'][index])
        diagnostics=dict(first.diagnostics,columns=columns,ocr_pass='左右分欄重讀',
                         sources=sources,scale=round(factor,2))
        if bad:diagnostics.update(conflict=True,conflicting_sides=bad)
        if len({i.category for i in picked if i.category})>1:
            for i in picked:i.warnings.append('替換兩側類別不一致，請核對。')
        return replace(first,items=picked,diagnostics=diagnostics,
                       text='【原圖】\n'+first.text+'\n【放大】\n'+second.text,
                       messages=[] if any(i.screen_side=='right' for i in picked)
                                else ['右側未讀到，請重新擷取完整替換面板。'])
    if first.mode=='appraisal' and second.mode=='appraisal' and first.items and second.items:
        if not disagree(first,second):
            corroborate(first.items[0],second.items[0],first.diagnostics['columns'][0],
                        second.diagnostics['columns'][0],'appraisal')
    if 'compare' in (first.mode,second.mode) and {first.mode,second.mode}=={'compare','detail'}:
        result=first if first.mode=='compare' else second
        result.diagnostics['ocr_pass']='採用雙欄結果（單欄無法交叉驗證）'
        for i in result.items:i.warnings.append('單次讀取未能分欄，請核對雙欄結果。')
        return result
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


def recognize_panel(engine,image,enhance=True):
    lines=engine.recognize(image)
    first=parse_fixed(lines,image)
    first.diagnostics['ocr_pass']='原圖'
    if not enhance or first.mode in ('blocked','overview'):return first
    small=bool(lines) and max(image.size)<=1050 and min(image.size)<460
    if not (small or 'column_recovery' in first.diagnostics or not first.items or any(i.warnings or not i.complete for i in first.items)):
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
    return combine(first,second,factor)


def signature(scan):
    # The persistent fingerprint deliberately ignores names. Monitoring must not.
    return '|'.join(i.screen_side+':'+i.name+':'+i.fingerprint()+':'+str(bool(i.warnings))
                    for i in scan.items)
