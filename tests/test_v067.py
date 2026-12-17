"""Comparison columns and short-title aliases. No user images needed."""
from dataclasses import replace
import queue
import unittest
from unittest.mock import Mock
from PIL import Image
from treasure.ocr import Line, preferred_preview
from treasure.recognition import combine, parse_fixed, conflicts, signature
from treasure.fixed import problems
from treasure.app import App

def line(t,x,y,c=.99):
    return Line(t,c,x-28,y-8,x+28,y+8)

def pair(h1='藏品属性',h2='品属性',left='+16.79%',right='+3.79%',numeric=.99):
    ls=[line('替换藏品',243,101),line('传奇卧羊首金琴钥',120,225),
        line('稀有掐丝镶嵌金辟邪',368,225),line('955398',134,251),line('145874',382,251),
        line('食物产量',80,309),line(left,203,309),line('煤矿产量',77,338),line('+12.7%',207,338),
        line('研究速度',79,368),line('+2.48%',206,368),line('治疗士兵消耗资源',100,390),
        line('减少',60,405),line('+11.31%',206,398),line('铁矿产量',79,428),line('+13.53%',203,428),
        line('步兵破坏力',319,309),line(right,439,309,numeric),line('训练弓兵资源消耗',334,331),
        line('减少',293,345,.79),line('+4.52%',440,338),line('兵营训练速度',328,368),line('+1.12%',443,369)]
    if h1:ls.append(line(h1,128,279))
    if h2:ls.append(line(h2,361,280))
    return sorted(ls,key=lambda l:(l.y,l.x))

def appraisal(n='师西篮',strength=.78,amount='+1.56%',numeric=.99):
    lines=[line(n,244,113,strength),line('47374',254,160),line('鉴定评分',242,413),
           line('1080',243,447),line('属性',243,575),line('训练骑兵资源消耗减少',160,606),
           line(amount,401,606,numeric),line('训练弓兵资源消耗减少',160,633),line('+2.23%',399,633),
           line('对比替换',157,774),line('继续',327,775)]
    return parse_fixed(lines,Image.new('RGB',(486,864),(11,130,65)))

class Replacement67(unittest.TestCase):
    def test_rebuild_both(self):
        for headers in [('藏品属性','品属性'),('慈品犀性','品属性'),('慈品犀性','薛品属性'),
                        (None,None),(None,'藏品属性'),('藏品属性',None)]:
            with self.subTest(headers=headers):
                r=parse_fixed(pair(*headers))
                self.assertEqual(r.mode,'compare')
                self.assertEqual(preferred_preview(r),1)
                a,b=r.items
                self.assertEqual((a.name,a.power,a.equipped),('卧羊首金琴钥','955398',True))
                self.assertEqual((b.name,b.power,b.equipped),('掐丝镶嵌金辟邪','145874',False))
                self.assertEqual([s.value for s in a.stats],['16.79','12.7','2.48','11.31','13.53'])
                self.assertEqual([(s.name,s.value) for s in b.stats],[('步兵破坏力','3.79'),
                     ('训练弓兵资源消耗减少','4.52'),('兵营训练速度','1.12')])
    def test_no_buttons_needed_with_two_known_titles(self):
        self.assertEqual(len(parse_fixed(pair(None,None)[1:]).items),2)
    def test_one_power_missing_never_pools_columns(self):
        r=parse_fixed([l for l in pair() if l.text!='145874'])
        self.assertFalse(r.items)
        self.assertTrue(r.diagnostics['incomplete_comparison'])
    def test_detail_button_is_not_banner(self):
        r=parse_fixed([l for l in pair() if l.x<235]+[line('替换藏品',118,475)])
        self.assertEqual(r.mode,'detail')
        self.assertEqual(len(r.items),1)
    def test_low_confidence_suffix_corroborated(self):
        r=combine(parse_fixed(pair()),parse_fixed(pair(None,None)),2)
        self.assertFalse(any(i.warnings for i in r.items))
    def test_low_numeric_confidence_still_requires_review(self):
        r=combine(parse_fixed(pair(numeric=.61)),parse_fixed(pair(numeric=.66)),2)
        self.assertTrue(r.items[1].warnings)
    def test_left_conflict_does_not_block_right(self):
        r=combine(parse_fixed(pair()),parse_fixed(pair(left='+6.79%')),2)
        self.assertTrue(conflicts(r,r.items[0]))
        self.assertFalse(conflicts(r,r.items[1]))
        self.assertFalse(r.items[1].warnings)
    def test_right_conflict_does_not_block_left(self):
        r=combine(parse_fixed(pair()),parse_fixed(pair(right='+37.9%')),2)
        self.assertFalse(conflicts(r,r.items[0]))
        self.assertTrue(conflicts(r,r.items[1]))
        self.assertFalse(r.items[1].complete)
    def test_new_right_name_resets_choice(self):
        r=parse_fixed(pair())
        changed=parse_fixed([replace(l,text='稀有鹰形金冠饰') if l.text.startswith('稀有') else l for l in pair()])
        self.assertEqual(preferred_preview(changed,r,0),1)
        self.assertNotEqual(signature(r),signature(changed))
    def test_left_collision_does_not_hide_right(self):
        r=combine(parse_fixed(pair()),parse_fixed(pair()),2)
        app=Mock(closed=False,ignore_scans=False,editor_open=False,events=queue.Queue(),
                 monitoring=True,t=str)
        app.store.observe.side_effect=[ValueError('same power'),('item',135)]
        app.events.put(('scan',r,2))
        App.poll(app)
        self.assertEqual(r.items[1].id,135)
        app.display_scan.assert_called_once_with(r)
        self.assertFalse(r.items[0].complete)

class Appraisal67(unittest.TestCase):
    def test_variants(self):
        for name in ('师西篮','师西簋','师西盒','师酉篮','师酉簋','师西算','师西簠'):
            i,=appraisal(name).items
            self.assertEqual((i.name,i.category,i.quality,i.power),('师酉簋','青铜簋','精良','47374'))
            self.assertFalse(problems(i))
    def test_needs_agreement_when_weak(self):
        r=appraisal()
        self.assertTrue(r.items[0].warnings)
        result=combine(r,appraisal('师西盒'),2.08)
        self.assertFalse(result.items[0].warnings)
        self.assertEqual([(s.name,s.value) for s in result.items[0].stats],
          [('训练骑兵资源消耗减少','1.56'),('训练弓兵资源消耗减少','2.23')])
    def test_no_blanket_replacement(self):
        for n in ('师西玉','师西','某西盒','师王篮'):
            self.assertTrue(problems(appraisal(n).items[0]))
    def test_dont_waive_numeric_warning(self):
        r=combine(appraisal(numeric=.8),appraisal('师西盒',numeric=.8),2)
        self.assertTrue(r.items[0].warnings)
    def test_disagreeing_power_or_stats(self):
        r=combine(appraisal(),appraisal('师西盒',amount='+15.6%'),2)
        self.assertTrue(conflicts(r,r.items[0]))
    def test_extremely_weak_alias_still_needs_confirmation(self):
        r=combine(appraisal(strength=.56),appraisal('师西盒',strength=.55),2)
        self.assertTrue(r.items[0].warnings)

class Runtime67(unittest.TestCase):
    def test_disable_telemetry_before_constructing_model(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import sys
        from treasure.ocr import Engine
        calls=[]
        def model(**kwargs):
            calls.append('model')
            return lambda *a,**k:([],None)
        ort=SimpleNamespace(disable_telemetry_events=lambda:calls.append('off'))
        with patch.dict(sys.modules,{'onnxruntime':ort,'rapidocr_onnxruntime':SimpleNamespace(RapidOCR=model)}):
            engine=Engine()
            for n in range(2):engine.recognize(Image.new('RGB',(12,30)))
        self.assertEqual(calls,['off','model'])
