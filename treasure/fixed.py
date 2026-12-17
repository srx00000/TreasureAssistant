"""Canonicalize before comparison. Unresolved readings stay in memory."""
from __future__ import annotations
import re
from decimal import Decimal
from dataclasses import replace
from .lexicon import NAMES, ALIASES, COUNTS
from .core import (Store, norm, one_ocr_edit, DEFAULT_CATEGORIES, NAME_READINGS,
                   CATEGORY_BADGE_READINGS, ATTRIBUTE_CATALOG, SEED_ATTRS)

ALIASES_ALL = {**NAME_READINGS, **ALIASES}
UNITS = {n:u for n,u in ATTRIBUTE_CATALOG}


def title(reading, category=''):
    reading = norm(reading)
    if reading=='折' and category=='青铜觥':
        return '折觥'
    return ALIASES_ALL.get(reading,reading)


def attribute(text):
    """Never use number or row position to guess a resource, stat or troop."""
    src = norm(text)
    plain = re.sub(r'[\[\](){}「」『』〈〉<>]', '', src).strip('·•:：')
    plain = plain.replace('土兵','士兵').replace('兵菅','兵营').replace('採集','采集')
    plain = plain.replace('產量','产量').replace('資源','资源')
    if plain.endswith(('读少','浦少')):plain=plain[:-2]+'减少'
    if plain=='建洁速度':plain='建造速度'
    if plain.startswith('全阵营'):
        plain = '[全阵营]'+plain[3:]
    if plain in UNITS:
        return plain,False
    # A single-edit suggestion is only safe with an unbroken subject.
    if len(plain)>=4 and re.fullmatch(r'[一-鿿\[\]]+',plain):
        guesses=[x for x in SEED_ATTRS if one_ocr_edit(plain,x,shared=3)]
        if len(guesses)==1:
            match=guesses[0]
            subjects=('训练骑兵','训练弓兵','训练步兵','训练士兵','[全阵营]士兵','治疗士兵',
                      '兵营训练','木材','铁矿','煤矿','食物','骑兵','步兵','弓兵','建造','研究','治疗','降低太学院','降低所有建筑')
            key=next((k for k in subjects if match.startswith(k)),None)
            # Ambiguous troop prefixes and short strings never pass by similarity alone.
            if key and plain.startswith(key):
                return match,True
    return src,False


def canonicalize(item, *, conflict=False, suggestions=False):
    changes=[]
    def note(before,after):
        if before!=after:changes.append(before+' → '+after)
    cat=norm(item.category)
    cat=CATEGORY_BADGE_READINGS.get(cat,cat)
    n=title(item.name,cat)
    if n not in NAMES and suggestions and len(n)>=3 and re.fullmatch(r'[一-鿿]+',n):
        possible=[x for x in NAMES if len(x)>=4 and one_ocr_edit(n,x,shared=3)]
        if len(possible)==1 and (not cat or NAMES[possible[0]]==cat):
            n=possible[0]
            item.warnings.append('依唯一近似名稱預填，請核對。')
    note(item.name,n)
    item.name=n
    if not cat and not conflict:cat=NAMES.get(n,'')
    note(item.category,cat)
    item.category=cat
    item.quality=norm(item.quality)
    for stat in item.stats:
        name,guess=attribute(stat.name)
        if guess and not suggestions:continue
        note(stat.name,name)
        stat.name=name
        if guess:item.warnings.append('近似詞條已預填「'+name+'」，請核對。')
    return changes


def problems(item):
    errors=[]
    if item.name not in NAMES:errors.append('名稱未能對上固定清單')
    elif NAMES[item.name]!=item.category:errors.append('類別與固定名稱不符')
    if item.category not in DEFAULT_CATEGORIES:errors.append('類別待核對')
    if item.quality and item.quality not in COUNTS:errors.append('品質未收錄')
    seen=set()
    for s in item.stats:
        if s.name not in UNITS:errors.append('詞條待選擇「'+s.name+'」')
        elif s.unit!=UNITS[s.name]:errors.append('單位不符「'+s.name+'」')
        if s.name in seen:errors.append('校正後有重複詞條')
        if s.unit=='' and Decimal(s.value)!=Decimal(s.value).to_integral_value():
            errors.append('固定數量應為整數')
        seen.add(s.name)
    return errors


def require(item):
    errors=problems(item)
    if errors:raise ValueError('、'.join(errors)+'。請用編輯／補正從清單選取。')


class FixedStore(Store):
    """The desktop application uses this store for all writes, including imports."""
    seed_names=NAMES
    def backup_and_clear(self,reset=False):
        from datetime import datetime
        import sqlite3
        backup_dir=self.path.parent/'backups'
        backup_dir.mkdir(exist_ok=True)
        target=backup_dir/(self.path.stem+'-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.sqlite3')
        target.touch(exist_ok=False)
        try:
            self.backup(target)
            copy=sqlite3.connect(str(target))
            try:
                if copy.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                    raise ValueError('備份驗證失敗，未清空。')
                for table in ('items','stats','drafts','settings','attributes','collection_names','categories'):
                    sql='SELECT count(*) FROM '+table
                    if copy.execute(sql).fetchone()!=self.conn.execute(sql).fetchone():
                        raise ValueError('備份件數異常，未清空。')
            finally:copy.close()
        except Exception:
            target.unlink(missing_ok=True)
            raise
        self.clear(reset_rules=reset,reset_settings=reset)
        return target
    def clear(self,reset_rules=False,reset_settings=False):
        super().clear(reset_rules,reset_settings)
        # Purge legacy OCR-only definitions on an explicit clear, retaining real rule directions.
        with self.conn:
            self.conn.execute('DELETE FROM collection_names')
            self.conn.executemany('INSERT INTO collection_names VALUES(?,?)',NAMES.items())
            for n,u in self.conn.execute('SELECT name,unit FROM attributes').fetchall():
                if (n,u) not in ATTRIBUTE_CATALOG:
                    self.conn.execute('DELETE FROM attributes WHERE name=? AND unit=?',(n,u))
            self.conn.execute('DELETE FROM categories')
            self.conn.executemany('INSERT INTO categories VALUES(?)',[(n,) for n in DEFAULT_CATEGORIES])
    def category_choices(self):return list(DEFAULT_CATEGORIES)
    def verified_category(self,category):return category in DEFAULT_CATEGORIES
    def name_categories(self):return dict(NAMES)
    def definitions(self):
        return {k:v for k,v in super().definitions().items() if k in ATTRIBUTE_CATALOG}
    def define(self,name,unit,direction):
        if (norm(name),unit) not in ATTRIBUTE_CATALOG:
            raise ValueError('請選擇固定詞條及對應單位。')
        return super().define(name,unit,direction)
    def _compatible_drafts(self,item):
        return [d for d in super()._compatible_drafts(item)
                if not d.name or title(d.name,d.category)==item.name]
    def _save(self,item,*args,**kwargs):
        require(item)
        # Keep raw glyphs in diagnostics, never in a confirmed stat row.
        clean=replace(item,stats=[replace(st,raw='') for st in item.stats])
        return super()._save(clean,*args,**kwargs)
    def stage(self,item,raw_text='',update_id=None):
        require(item)
        # An old draft without a name may still be corrected explicitly.
        collision=self.conn.execute('SELECT id,name,category FROM drafts WHERE fingerprint=?',
                                    (item.fingerprint(),)).fetchone()
        if collision and collision[0]!=update_id and collision[1] and title(collision[1],collision[2])!=item.name:
            raise ValueError('已有同戰力、同詞條的不同名稱草稿。請先核對原草稿。')
        return super().stage(item,raw_text,update_id)
    def observe(self,item,confirmed=False,raw_text=''):
        require(item)
        row=self.conn.execute('SELECT name FROM items WHERE fingerprint=?',(item.fingerprint(),)).fetchone()
        if row and row[0] and row[0]!=item.name:
            raise ValueError('另有同戰力、同詞條但不同名稱的紀錄，未自動合併。請核對原件。')
        draft=self.conn.execute('SELECT name,category FROM drafts WHERE fingerprint=?',(item.fingerprint(),)).fetchone()
        if draft and draft[0] and title(draft[0],draft[1])!=item.name:
            raise ValueError('已有同戰力、同詞條的不同名稱草稿。請先核對原草稿。')
        if confirmed and (item.warnings or not item.complete or not item.power
                          or len(item.stats)!=COUNTS.get(item.quality)):
            confirmed=False
        return super().observe(item,confirmed,raw_text)
    def confirm_visible(self,item):
        require(item)
        if not item.complete or len(item.stats)!=COUNTS.get(item.quality):
            raise ValueError('請用編輯／補正核對缺漏或未揭示的詞條。')
        return super().confirm_visible(item)
