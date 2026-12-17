from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock
import sqlite3
from dataclasses import replace
from PIL import Image
from treasure.app import App,Store
from treasure.fixed import NAMES,ALIASES_ALL,canonicalize,attribute,require,problems,UNITS
from treasure.core import Stat,Item,traditional,norm,Store as Legacy
from treasure.ocr import Line
from treasure.recognition import recognize_panel,parse_fixed,signature

def card(name='父丁铜篮',badge='青钢篮',s1='木材产量',s2='全阵营]土兵防御力'):
    def word(s,x,y):
        return Line(s,.99,x-34,y-8,x+34,y+8)
    return [word(badge,122,75),word('精良'+name,158,100),word('47125',180,130),
            word('藏品属性',181,160),word(s1,100,195),word('+1.66%',260,195),
            word(s2,102,230),word('+2.11%',260,230),word('卸下',252,325)]

def scale(lines,f):
    return [replace(l,left=l.left*f,right=l.right*f,top=l.top*f,bottom=l.bottom*f) for l in lines]

class Catalog66(TestCase):
    def test_names_and_units(self):
        self.assertEqual((len(NAMES),len(set(NAMES.values())),len(UNITS)),(47,12,36))
        self.assertTrue(all(norm(traditional(s))==s for s in list(NAMES)+list(UNITS)))
        self.assertTrue(set(ALIASES_ALL.values())<=set(NAMES))
        for n,c in NAMES.items():
            it=parse_fixed(card(n,c)).items[0]
            self.assertEqual((it.name,it.category),(n,c))
            self.assertEqual(problems(it),[])
        for n,u in UNITS.items():self.assertEqual(attribute(n),(n,False))
    def test_ding(self):
        i=parse_fixed(card()).items[0]
        self.assertEqual((i.name,i.category),('父丁铜簋','青铜簋'))
        self.assertFalse(i.warnings)
        self.assertEqual(i.stats[1].name,'[全阵营]士兵防御力')
    def test_fold_verified_badge_only(self):
        self.assertEqual(parse_fixed(card('折','青铜能')).items[0].name,'折觥')
        self.assertTrue(problems(parse_fixed(card('折','青铜壶')).items[0]))
    def test_old_character(self):
        for name in ('曾中斿父方壺','曾中游父方壶','曾仲游父方壶'):
            i=parse_fixed(card(name,'青铜壶')).items[0]
            self.assertEqual(i.name,'曾中斿父方壶')
    def test_real_variants(self):
        self.assertEqual(attribute('（全陣營】土兵生命值')[0],'[全阵营]士兵生命值')
        self.assertEqual(attribute('训练土兵消耗资源减少')[0],'训练士兵消耗资源减少')
        self.assertEqual(attribute('治疗士兵消耗资源减少')[0],'治疗士兵消耗资源减少')
        self.assertEqual(attribute('训练弓兵资源消耗读少')[0],'训练弓兵资源消耗减少')
    def test_no_guess_troops_or_resources(self):
        for label in ('兵攻击力','乙兵生命值','X矿产量','训练兵资源消耗减少','采集速度'):
            self.assertNotIn(attribute(label)[0],UNITS)
    def test_conflict_and_unknown(self):
        for item in (parse_fixed(card('父丁铜簋','青铜鼎')).items[0],parse_fixed(card('某新器','青铜觥')).items[0]):
            self.assertTrue(problems(item))
    def test_only_suggest(self):
        item=parse_fixed(card(s1='木材产星')).items[0]
        self.assertEqual(item.stats[0].name,'木材产量')
        self.assertTrue(item.warnings)
    def test_readonly_new_rule(self):
        self.assertTrue(problems(parse_fixed(card(s1='兵营训练容量')).items[0]))
        self.assertTrue(problems(parse_fixed(card(s1='全阵营士兵防御力')).items[0]))
    def test_same_numbers_different_name_do_not_agree(self):
        a=parse_fixed(card());b=parse_fixed(card('伯旅父簋','青铜簋'))
        self.assertNotEqual(signature(a),signature(b))
    def test_recheck_from_empty(self):
        eng=Mock()
        eng.recognize.side_effect=[[],scale(card(),2.25)]
        r=recognize_panel(eng,Image.new('RGB',(400,390)))
        self.assertEqual(r.items[0].name,'父丁铜簋')
        self.assertEqual(eng.recognize.call_count,2)
    def test_no_cross_pass_mixing(self):
        eng=Mock()
        other=scale(card(),2.25);other[5].text='+16.6%'
        eng.recognize.side_effect=[card(),other]
        r=recognize_panel(eng,Image.new('RGB',(400,390)))
        self.assertTrue(r.diagnostics['conflict'])
        self.assertFalse(r.items[0].complete)
    def test_no_retry_when_disabled(self):
        eng=Mock();eng.recognize.return_value=card()
        recognize_panel(eng,Image.new('RGB',(400,390)),False)
        self.assertEqual(eng.recognize.call_count,1)

class Store66(TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.path=Path(t.name)/'inventory.sqlite3'
        self.db=Store(self.path);self.addCleanup(self.db.close)
        self.item=parse_fixed(card()).items[0]
    def test_catalog_is_seeded(self):
        self.assertEqual(self.db.conn.execute('SELECT count(*) FROM collection_names').fetchone()[0],47)
        self.assertEqual(len(self.db.definitions()),36)
        self.assertEqual(len(self.db.category_choices()),12)
        self.assertFalse(self.db.items())
    def test_unknown_never_stored(self):
        for bad in (replace(self.item,name='父丁銅繪'),replace(self.item,category='青铜壶'),
                    replace(self.item,stats=[Stat('兵营训练容量','3','%')]),replace(self.item,stats=[Stat('未知产量',4)])):
            for fun in (self.db.confirm_visible,self.db.stage,self.db.save,self.db.observe):
                with self.assertRaises(ValueError):fun(bad)
        self.assertEqual(self.db.items()+self.db.drafts(),[])
        self.assertEqual(self.db.conn.execute('SELECT count(*) FROM attributes').fetchone()[0],36)
    def test_valid_auto(self):
        self.assertEqual(self.db.observe(self.item)[0],'draft')
        self.assertEqual(self.db.observe(self.item,True)[0],'item')
        self.assertEqual(self.db.observe(self.item,True)[0],'item')
        self.assertEqual(self.db.drafts(),[])
        self.assertEqual(self.db.items()[0].quantity,1)
    def test_suspect_no_auto(self):
        for item in [replace(self.item,warnings=['low confidence']),replace(self.item,complete=False)]:
            self.assertEqual(self.db.observe(item,True)[0],'draft')
        self.assertFalse(self.db.items())
    def test_backup_and_clear(self):
        self.db.setting('region',dict(left=20))
        self.db.define('木材产量','%',-1)
        self.db.observe(self.item,True)
        target=self.db.backup_and_clear()
        c=sqlite3.connect(target)
        try:self.assertEqual(c.execute('SELECT name FROM items').fetchone()[0],'父丁铜簋')
        finally:c.close()
        self.assertEqual(self.db.get_setting('region'),dict(left=20))
        self.assertEqual(self.db.definitions()['木材产量','%'],-1)
        self.assertFalse(self.db.items())
        self.assertEqual(self.db.observe(self.item,True),('item',1))
    def test_backup_error_never_clears(self):
        self.db.observe(self.item,True)
        with patch.object(self.db,'backup',side_effect=OSError('write failure')):
            with self.assertRaises(OSError):self.db.backup_and_clear()
        self.assertEqual(len(self.db.items()),1)
    def test_legacy_data_not_learned(self):
        old=Legacy(self.path)
        try:old.save(Item('偶人','未知偶人','精良','12345',[Stat('錯字詞條','4')]),True)
        finally:old.close()
        self.assertEqual(len(self.db.items()),1)
        self.assertFalse(self.db.inferred_category('未知偶人'))
        self.assertNotIn(('错字词条','%'),self.db.definitions())
        self.db.backup_and_clear()
        self.assertEqual(self.db.conn.execute('SELECT count(*) FROM attributes').fetchone()[0],36)
    def test_import_known(self):
        item=Item('','父丁铜篮','精良','50500',[Stat('训练土兵消耗资源减少','1.23')])
        canonicalize(item)
        self.db.stage(item)
        self.assertEqual(self.db.drafts()[0].stats[0].name,'训练士兵消耗资源减少')
    def test_incomplete_quick(self):
        with self.assertRaises(ValueError):self.db.confirm_visible(replace(self.item,complete=False))
    def test_different_title_must_not_replace_draft(self):
        self.db.stage(self.item)
        other=replace(self.item,name='伯旅父簋')
        for auto in (False,True):
            with self.assertRaises(ValueError):self.db.observe(other,confirmed=auto)
        self.assertEqual([i.name for i in self.db.drafts()],['父丁铜簋'])
        self.assertFalse(self.db.items())
    def test_clean_stat_fields(self):
        self.db.observe(self.item,True)
        self.assertTrue(all(s.raw=='' and s.name in UNITS for s in self.db.items()[0].stats))
    def test_demo_seed(self):
        App.seed_demo(Mock(store=self.db))
        self.assertEqual(len(self.db.items()),2)
    def test_poll_skips_conflicting_reads(self):
        import queue
        scan=parse_fixed(card())
        scan.diagnostics['conflict']=True
        app=Mock(closed=False,ignore_scans=False,editor_open=False,events=queue.Queue(),store=self.db,
                 monitoring=True,t=str)
        app.events.put(('scan',scan,2))
        App.poll(app)
        app.pause_writes.assert_called_once()
        app.display_scan.assert_called_once()
        self.assertEqual(self.db.items()+self.db.drafts(),[])
