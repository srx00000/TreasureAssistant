"""Screen-layout-aware OCR parsing. No screenshot persistence or network calls."""
from __future__ import annotations
from dataclasses import dataclass, field
import re
from statistics import median
from .core import (
    Item, Stat, norm, DEFAULT_CATEGORIES, NAME_CATEGORIES, NAME_READINGS, CATEGORY_BADGE_READINGS, category_group,
    catalog_name_matches, one_ocr_edit, ATTRIBUTE_CATALOG,
)

@dataclass
class Line:
    text:str
    confidence:float
    left:float
    top:float
    right:float
    bottom:float
    @property
    def x(self):return (self.left+self.right)/2
    @property
    def y(self):return (self.top+self.bottom)/2
    @property
    def height(self):return max(1,self.bottom-self.top)

@dataclass
class Scan:
    mode:str
    items:list[Item]
    messages:list[str]
    text:str
    diagnostics:dict = field(default_factory=dict)

NUM = re.compile(r'([+\-]?\d+(?:[.,]\d+)?)\s*(%?)')
QUALITIES=('普通','精良','稀有','史诗','传奇')

def preferred_preview(scan,previous_scan=None,previous_index=-1):
    if not scan.items:return -1
    if scan.mode!='compare':return 0
    right=next((i for i,item in enumerate(scan.items) if item.screen_side=='right'),min(1,len(scan.items)-1))
    if previous_scan and previous_scan.mode=='compare' and 0<=previous_index<len(scan.items) and len(previous_scan.items)==len(scan.items):
        old_right=next((i for i,item in enumerate(previous_scan.items) if item.screen_side=='right'),min(1,len(previous_scan.items)-1))
        prior=previous_scan.items[old_right]
        current=scan.items[right]
        if (prior.name==current.name and prior.screen_side==current.screen_side
                and prior.fingerprint()==current.fingerprint()):return previous_index
    return right

def result_lines(results):
    lines=[]
    for box,text,score in results or []:
        xs=[p[0] for p in box];ys=[p[1] for p in box]
        lines.append(Line(norm(text),float(score),min(xs),min(ys),max(xs),max(ys)))
    return sorted(lines,key=lambda l:(l.y,l.x))

def attribute_headers(lines):
    """Allow one misread title glyph only with a nearby identity and value row."""
    target='藏品属性';headers=[]
    for line in lines:
        if line.text==target:headers.append(line);continue
        if len(line.text)!=len(target) or sum(a!=b for a,b in zip(line.text,target))!=1 or line.confidence<.65:continue
        span=max(line.right-line.left,line.height*3)
        identity=any(l.bottom<line.top and 0<line.y-l.y<max(240,line.height*16)
                     and abs(l.x-line.x)<span*1.5 and any(l.text.startswith(q) for q in QUALITIES) for l in lines)
        value=any(line.bottom<l.y<line.y+max(180,line.height*12)
                  and line.x<l.right<line.x+span*3
                  and re.search(r'[+\-]\d+(?:[.,]\d+)?%?$',l.text) for l in lines)
        if identity and value:headers.append(line)
    return headers

def appraisal_layout(lines):
    """Require the full result panel, using its score label and footer as anchors."""
    def only(candidates):
        return candidates[0] if len(candidates)==1 else None
    header=only([l for l in lines if l.text=='属性'])
    score=only([l for l in lines if l.text=='鉴定评分'])
    footer=only([l for l in lines if l.text=='对比替换'])
    if not (header and score and footer and score.y<header.y<footer.y):
        return None
    span=header.y-score.y
    if abs(header.x-score.x)>.4*span or not .55*span<footer.y-header.y<2*span:
        return None
    # The numeric score is below the score label. Power is far above it, under the title.
    power=only([l for l in lines if 1.05*span<score.y-l.y<2.2*span
                and abs(l.x-header.x)<span*.5 and re.fullmatch(r'[^0-9]{0,2}[0-9]{4,12}',l.text)])
    if not power:return None
    names=[l for l in lines if 0<power.y-l.y<.7*span and abs(l.x-header.x)<span*.6
           and re.fullmatch(r'[一-鿿]{1,24}',l.text)]
    if not names:return None
    return header,sorted(names,key=lambda l:(l.y,l.x)),power,footer


def appraisal_quality(image,header,power):
    """Sample both sides of the title area, clear of the item, score and buttons."""
    if image is None:return ''
    from colorsys import rgb_to_hsv
    span=header.y-power.y
    colors=[]
    for dx in (-.38,.38):
        for dy in (-.08,.05,.16):
            x,y=round(header.x+span*dx),round(power.y+span*dy)
            if not (0<=x<image.width and 0<=y<image.height):return ''
            pixel=image.getpixel((x,y))
            if not isinstance(pixel,tuple) or len(pixel)<3:return ''
            r,g,b=pixel[:3]
            h,s,v=rgb_to_hsv(r/255,g/255,b/255)
            if s<.35 or v<.3:continue
            hue=h*360
            for lo,hi,q in [(95,165,'精良'),(194,235,'稀有'),(255,305,'史诗'),(15,48,'传奇')]:
                if lo<=hue<=hi:colors.append(q)
    return colors[0] if len(colors)>=5 and len(set(colors))==1 else ''


def monitor_thumbnail(image):
    """Mask the animated model only for a portrait panel with a coloured result screen."""
    rgb=image.resize((96,128)).convert('RGB')
    gray=rgb.convert('L')
    if .49<=image.width/image.height<=.64:
        # The gold attribute bar and the two blue buttons distinguish the result panel.
        def gold(x,y):
            r,g,b=rgb.getpixel((x,y))
            return r>150 and r>g>b+40
        def blue(x,y):
            r,g,b=rgb.getpixel((x,y))
            return b>g>r+45 and b>140
        if (any(gold(25,y) and gold(70,y) for y in range(82,90))
                and any(blue(21,y) and blue(55,y) for y in range(110,119))):
            gray.paste(0,(0,33,96,81))
    return gray


def parse(lines:list[Line],category_for_name=None,*,image=None):
    text='\n'.join(l.text for l in lines)
    # High-specificity app labels detect self-capture before any gear is staged.
    markers=('选取游戏区域','只在自己的藏品详情','重复辨识一致后','本次辨识结果',
             '结果/比较物件','结果/比较对象','其他最高','本件值','核对/编辑资料',
             '持有库/回收检查','擷取一次','即时判断','用途配装','核对/编辑本件')
    check_text=text.replace('／','/')
    hits=sorted({m for m in markers if norm(m).replace('／','/') in check_text})
    if len(hits)>=2 or '自己的藏品详情/替换/回收' in check_text:
        return Scan('blocked',[],['偵測到助手介面遮擋；請重新擷取，不會寫入持有庫。'],text,{'self_capture_markers':hits})
    headers=attribute_headers(lines)
    appraisal=None if headers else appraisal_layout(lines)
    if appraisal:headers=[appraisal[0]]
    if not headers:
        if '鉴定评分' in text or '对比替换' in text:
            return Scan('none',[],['鑑定畫面不完整，請框入名稱、戰力、鑑定評分、屬性和下方按鈕。'],text)
        categories=sorted({l.text for l in lines if l.text in DEFAULT_CATEGORIES})
        if len(categories)>=2:
            return Scan('overview',[],['已識別藏品總覽欄位；請打開單件詳情或替換畫面以收錄完整屬性。'],text,{'categories':categories,'groups':sorted({category_group(c) for c in categories})})
        numbers=sum(bool(NUM.fullmatch(l.text)) for l in lines)
        reason='讀到數值，但未找到完整「藏品屬性」標題；可能被視窗遮擋或選區裁切，請重新框選完整面板。' if numbers else '未找到藏品詳情；請在遊戲打開單件詳情、替換或回收預覽。'
        return Scan('none',[],[reason],text,{'numeric_lines':numbers})
    best=[]
    for h in headers:
        group=[j for j in headers if abs(h.y-j.y)<max(h.height,j.height)]
        if len(group)>len(best):best=group
    headers=sorted(best,key=lambda l:l.x)[:2]
    recycle_title=any(l.text=='藏品回收' and l.bottom<headers[0].top and headers[0].y-l.y<max(400,headers[0].height*30) for l in lines)
    mode='appraisal' if appraisal else 'compare' if len(headers)==2 else 'recycle' if recycle_title else 'detail'
    items=[];messages=[];diagnostics={'columns':[],'attribute_headers':[{'text':h.text,'recovered':h.text not in ('藏品属性','属性')} for h in headers]}
    mids=[(headers[0].x+headers[1].x)/2] if len(headers)==2 else []
    ignored={'查看','生效中','卸下','替换藏品','藏品回收','藏宝阁','藏品总战力','属性预览','精美饰物','祭祀礼乐'}
    for idx,header in enumerate(headers):
        column=[l for l in lines if not mids or (l.x<mids[0] if idx==0 else l.x>=mids[0])]
        if appraisal:
            _,titles,power_line,footer=appraisal
            name=''.join(l.text for l in titles)
            quality=appraisal_quality(image,header,power_line)
            power=re.sub(r'\D','',power_line.text)
            level='';above=[];qline=None;name_y=titles[0].y
            diagnostics['appraisal']={'raw_title':name,'quality_by_color':quality,'power_text':power_line.text}
        else:
            above=[l for l in column if l.bottom<header.top and header.y-l.y<max(240,header.height*16)]
            quality_lines=[l for l in above if any(l.text.startswith(q) for q in QUALITIES)]
            qline=min(quality_lines,key=lambda l:abs(l.y-(header.y-55))) if quality_lines else None
            quality=next((q for q in QUALITIES if qline and qline.text.startswith(q)),'')
            level_lines=[l for l in above if header.y-l.y<140 and re.fullmatch(r'(?:等级[:：]?|Lv\.?|LV\.?|lv\.?)[0-9]{1,4}',l.text)]
            level=re.search(r'[0-9]+',level_lines[0].text).group() if len(level_lines)==1 else ''
            name=qline.text[len(quality):] if qline else ''
            if qline and not name:
                peers=[l for l in above if abs(l.y-qline.y)<qline.height and l is not qline and l.text not in ignored
                       and re.search(r'[\u4e00-\u9fff]',l.text) and not re.search(r'\d',l.text)]
                name=''.join(l.text for l in sorted(peers,key=lambda l:(l.y,l.x)))
            if not qline:
                names=[l for l in above if 3<=len(l.text)<=30 and l.text not in ignored and l.text not in DEFAULT_CATEGORIES
                       and re.search(r'[\u4e00-\u9fff]',l.text) and not re.search(r'\d',l.text) and header.y-l.y<130]
                if names:name=min(names,key=lambda l:abs(l.y-(header.y-55))).text
            name_y=qline.y if qline else header.y-60
            power_lines=[l for l in above if l not in level_lines and re.fullmatch(r'[^\d]{0,2}\d{4,12}',l.text) and l.y>name_y]
            power=re.sub(r'\D','',min(power_lines,key=lambda l:abs(l.y-(header.y-25))).text) if power_lines else ''
        original_name=name;name=NAME_READINGS.get(name,name)
        category=''
        badges=[l for l in above if l.text in DEFAULT_CATEGORIES and header.y-l.y<160]
        if badges:category=min(badges,key=lambda l:abs(l.y-name_y)).text
        badge_text = ''
        if not category and qline and mode == 'detail':
            possible=[l for l in above if 1<=len(l.text)<=8 and 8<qline.y-l.y<45 and l.text not in ignored and not re.search(r'\d',l.text)]
            if len(possible) == 1:
                badge_text = possible[0].text
        corrected_category = CATEGORY_BADGE_READINGS.get(badge_text, '')
        if not corrected_category and badge_text and re.fullmatch(r'[\u4e00-\u9fff]+', badge_text):
            badge_matches = [slot for slot in DEFAULT_CATEGORIES if one_ocr_edit(badge_text, slot, shared=2)]
            if len(badge_matches) == 1:
                corrected_category = badge_matches[0]
        category = category or corrected_category
        if name == '折' and category == '青铜觥':
            name = '折觥'
        known_category = NAME_CATEGORIES.get(name) or (category_for_name(name) if category_for_name else '')
        name_candidates = () if known_category else catalog_name_matches(name)
        candidate_categories = {NAME_CATEGORIES[candidate] for candidate in name_candidates}
        if len(candidate_categories) == 1:
            known_category = next(iter(candidate_categories))
        category_conflict = bool(category and (
            (known_category and category != known_category)
            or (candidate_categories and category not in candidate_categories)))
        if len(name_candidates) == 1 and not category_conflict:
            name = name_candidates[0]
        category = '' if category_conflict else category or known_category or ''
        after=[l for l in column if l.top>header.bottom and l.text in ('替换藏品','卸下','穿戴','普通','精良','可获得','回收','展示藏品对比','显示藏品对比','藏品对比')]
        stop=min([l.top for l in after]+[header.y+max(330,header.height*22)])
        if appraisal:stop=footer.top
        body=[l for l in column if header.bottom<l.y<stop]
        values=[];bad_numbers=[]
        for l in body:
            if NUM.fullmatch(l.text) and l.x>header.x:values.append((l,l.text,''))
            else:
                m=re.search(r'([+\-]\d+(?:[.,]\d+)?%?)$',l.text)
                if m and re.search(r'[\u4e00-\u9fff]',l.text[:m.start()]):values.append((l,m.group(),l.text[:m.start()]))
                elif l.x>header.x and re.search(r'\d',l.text) and not re.search(r'[\u4e00-\u9fff]',l.text) and any(c in l.text for c in '%+-'):
                    bad_numbers.append(l)
        values.sort(key=lambda v:v[0].y)
        # Build text rows independently of numbers, so a missing number cannot join adjacent rows.
        inline_lines={id(v[0]) for v in values if v[2]}
        positions=[v[0].left if not v[2] else v[0].right-len(v[1])*v[0].height*.55 for v in values]+[l.left for l in bad_numbers]
        value_left=median(positions) if positions else header.x+40
        labels=[l for l in body if id(l) not in inline_lines and re.search(r'[\u4e00-\u9fff]',l.text)
                and l.text not in ignored and l.right<=value_left+8]
        labels.sort(key=lambda l:(l.y,l.x))
        text_height=median([l.height for l in labels]) if labels else header.height
        gaps=[values[j][0].y-values[j-1][0].y for j in range(1,len(values)) if values[j][0].y-values[j-1][0].y>text_height*.65]
        threshold=min(text_height*1.25,median(gaps)*.60) if gaps else text_height*1.25
        groups=[]
        def anchor(line):
            return min(range(len(values)),key=lambda j:abs(line.y-values[j][0].y)) if values else None
        for l in labels:
            if groups and l.y-groups[-1][-1].y<=max(4,threshold) and anchor(l)==anchor(groups[-1][0]):groups[-1].append(l)
            else:groups.append([l])
        def distance(y,group):
            top=min(l.top for l in group);bottom=max(l.bottom for l in group)
            return max(top-y,y-bottom,0)
        stats=[];warnings=[];scores=[qline.confidence] if qline else [header.confidence];unpaired=[];used=set()
        if category_conflict:
            warnings.append('擺放類別與名稱對照不一致，請在核對頁選擇正確類別。')
        elif name_candidates and name != original_name:
            warnings.append(f'依部分名稱對照：{original_name} → {name}（{category}），請核對。')
        elif len(name_candidates) > 1:
            candidates_text = '、'.join(name_candidates)
            warnings.append(f'名稱對應多筆藏品：{candidates_text}，請核對。')
        if corrected_category and not category_conflict:
            warnings.append(f'類別字樣可能誤讀：{badge_text} → {corrected_category}，請核對。')
        # Known title glyphs are consistently dropped in the large stylised font.
        trusted_alias=bool(appraisal and original_name in ('龙纹兄','龙纹兄能')
                           and name=='龙纹兕觥' and category=='青铜觥')
        # Track weak title glyphs and the wrapped suffix separately. They may
        # be corroborated by another pass. Never relax numeric confidence.
        essential=[header.confidence] if appraisal else scores.copy()
        weak_suffix=False
        if appraisal:
            essential.extend([power_line.confidence,footer.confidence])
            scores.extend([power_line.confidence,footer.confidence])
            if not trusted_alias:scores.extend(l.confidence for l in titles)
            elif min(l.confidence for l in titles)<.80:warnings.append('鑑定名稱不清楚，請核對。')
            if not any(l.text=='继续' and abs(l.y-footer.y)<footer.height for l in lines):
                warnings.append('鑑定按鈕不完整，請核對。')
        if name != original_name and not name_candidates and not trusted_alias:
            warnings.append('名稱字樣依內建對照補正，請核對：'+original_name+' → '+name)
        for vl,token,inline in values:
            options=[(distance(vl.y,g),j,g) for j,g in enumerate(groups) if j not in used]
            options.sort(key=lambda entry:(entry[0],abs(vl.y-sum(l.y for l in entry[2])/len(entry[2]))))
            matched=[]
            if options and options[0][0]<=max(4,text_height*.40):
                _,j,matched=options[0];used.add(j)
            label=(inline+''.join(l.text for l in sorted(matched,key=lambda l:(l.y,l.x)))).strip('·:：')
            if len(label)<2 or not re.search(r'[\u4e00-\u9fff]',label):
                if token.startswith(('+','-')) or '%' in token:unpaired.append(token)
                continue
            match=NUM.fullmatch(token)
            if not match:unpaired.append(token);continue
            score=min([vl.confidence]+[l.confidence for l in matched])
            try:stats.append(Stat(label,match.group(1).replace(',','.'),match.group(2),score,label))
            except ValueError:unpaired.append(token);continue
            essential.append(vl.confidence)
            for part in matched:
                if part.text=='减少' and len(matched)>1 and .60<=part.confidence<.90 and (label,'%') in ATTRIBUTE_CATALOG:
                    weak_suffix=True
                else:essential.append(part.confidence)
            scores.append(score)
        missing_labels=[''.join(l.text for l in group) for j,group in enumerate(groups) if j not in used]
        if unpaired:warnings.append('有數值缺少對應屬性名稱：'+'、'.join(unpaired))
        if missing_labels:warnings.append('屬性缺少可讀數值：'+'、'.join(missing_labels))
        if bad_numbers:warnings.append('數值文字未能解析：'+'、'.join(l.text for l in bad_numbers))
        hidden=any(any(m in l.text for m in ('待揭示','未揭示','隐藏属性','待揭露')) for l in body)
        if hidden:warnings.append('存在未揭示屬性')
        if not category:warnings.append('擺放類別未讀到，請在核對頁選擇')
        if not quality:warnings.append('品質未讀到；可核對屬性後手動保存')
        if not name:warnings.append('名稱未讀到，請選擇固定名稱。')
        if not power:warnings.append('戰力未讀到（次要資訊，可留空）')
        if appraisal and any((s.name,s.unit) not in ATTRIBUTE_CATALOG for s in stats):
            warnings.append('鑑定詞條或單位不在固定清單，請核對。')
        expected={'普通':1,'精良':2,'稀有':3,'史诗':4,'传奇':5}.get(quality)
        if appraisal and quality and len(stats)!=expected:
            warnings.append('鑑定底色與詞條數不符，請核對品質及完整屬性。')
        if expected is None or len(stats)!=expected:warnings.append('請核對屬性是否完整；已配對 '+str(len(stats))+' 項')
        if len({(s.name,s.unit) for s in stats})!=len(stats):warnings.append('存在重複屬性')
        if min(scores)<.90:warnings.append('部分文字不清楚，請核對')
        diagnostics['columns'].append({'column':idx+1,'numeric_rows':len(values),'paired_attributes':len(stats),'unpaired_values':unpaired,'missing_category':not bool(category),'missing_quality':not bool(quality),'unpaired_labels':missing_labels,'unreadable_numbers':[l.text for l in bad_numbers]})
        info=diagnostics['columns'][-1]
        info['original_name']=original_name
        info['essential_confidence']=min(essential)
        if appraisal:info['title_confidence']=min(l.confidence for l in titles)
        if weak_suffix:info['weak_suffix']=True
        if not appraisal and power_lines:
            power_read=min(power_lines,key=lambda l:abs(l.y-(header.y-25)))
            if power_read.confidence<.90:warnings.append('戰力辨識信心不足，請核對。')
        if badge_text:diagnostics['columns'][-1]['raw_category_badge']=badge_text
        if category_conflict:diagnostics['columns'][-1]['category_conflict']=True
        if name_candidates:diagnostics['columns'][-1]['name_candidates']=list(name_candidates)
        if category and (corrected_category or name_candidates or name != original_name):
            diagnostics['columns'][-1]['inferred_category']=True
        if not stats:
            messages.append('第 '+str(idx+1)+' 欄讀到 '+str(len(values))+' 個數值，但沒有完整屬性名稱；請確認未被其他視窗遮擋。')
            if not (power and (name or category)):continue
        complete=bool(stats) and not (unpaired or missing_labels or bad_numbers or hidden) and expected is not None and len(stats)==expected and len({(s.name,s.unit) for s in stats})==len(stats)
        equipped=(idx==0 and mode=='compare') or (mode=='detail' and any(l.text=='卸下' for l in after))
        items.append(Item(category,name,quality,power,stats,equipped,min(scores),warnings,mode,complete=complete,level=level,screen_side=('left' if idx==0 else 'right') if mode=='compare' else ''))
    if mode=='compare' and any(l.text=='替换藏品' for l in lines) and len(items)==2:
        categories={i.category for i in items if i.category}
        if len(categories)==1 and not any(c.get('category_conflict') for c in diagnostics['columns']):
            category=next(iter(categories))
            inferred_slot = any(c.get('inferred_category') for c in diagnostics['columns'])
            for item,column in zip(items,diagnostics['columns']):
                if not item.category:
                    if any(NAME_CATEGORIES[n] != category for n in column.get('name_candidates', [])):
                        continue
                    item.category=category
                    item.warnings=[w for w in item.warnings if w!='擺放類別未讀到，請在核對頁選擇']
                    if inferred_slot:
                        item.warnings.append('類別沿用另一側的辨識建議，請核對。')
                    column['missing_category']=False;column['category_source']='same_replacement_slot'
        elif len(categories)>1:
            for item in items:item.warnings.append('替換兩側類別不一致，請核對欄位類別。')
    if not items and not messages:messages.append('找到屬性面板，但尚無可配對的屬性；請完整框選左側名稱與右側數值。')
    return Scan(mode,items,messages,text,diagnostics)

class Engine:
    def __init__(self):self.engine=None
    def recognize(self,image):
        import numpy as np
        if self.engine is None:
            import onnxruntime as ort
            ort.disable_telemetry_events()
            from rapidocr_onnxruntime import RapidOCR
            self.engine=RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
        rgb=image.convert('RGB')
        result,_=self.engine(np.asarray(rgb)[:,:,::-1].copy(),use_cls=False)
        return result_lines(result)
