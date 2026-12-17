import unittest
from dataclasses import replace
from PIL import Image
from treasure.ocr import Line, parse, monitor_thumbnail

def card():
    def line(text,x,y):
        return Line(text,.99,x-20,y-9,x+20,y+9)
    return [line('龙纹兄',240,118),line('X113000',240,165),line('仿品',240,204),
            line('鉴定评分',240,418),line('2520',240,452),line('刻龙纹',125,513),
            line('属性',240,580),line('建造速度',110,610),line('+0.36%',400,610),
            line('研究速度',110,638),line('+0.36%',400,638),
            line('降低所有建筑建造消耗',170,665),line('+0.41%',400,665),
            line('对比替换',156,779),line('继续',327,780)]

class AppraisalTests(unittest.TestCase):
    def setUp(self):
        self.image=Image.new('RGB',(480,865),(45,96,195))
    def test_title_and_stat_rows(self):
        scan=parse(card(),image=self.image)
        self.assertEqual(scan.mode,'appraisal')
        i,=scan.items
        self.assertEqual((i.name,i.category,i.power,i.quality,i.level),('龙纹兕觥','青铜觥','113000','稀有',''))
        self.assertTrue(i.complete)
        self.assertFalse(i.equipped or i.warnings)
        self.assertEqual([s.value for s in i.stats],['0.36','0.36','0.41'])
    def test_incomplete_layout(self):
        for key in ['对比替换','鉴定评分','属性','X113000','龙纹兄']:
            self.assertFalse(parse([l for l in card() if l.text!=key],image=self.image).items)
    def test_missing_row_never_assumes_lower_quality(self):
        scan=parse([l for l in card() if l.y!=638],image=self.image)
        self.assertFalse(scan.items[0].complete)
        self.assertTrue(scan.items[0].warnings)
    def test_uncertain_colour(self):
        self.assertFalse(parse(card()).items[0].quality)
        self.assertTrue(parse(card(),image=Image.new('RGB',(480,865),'gray')).items[0].warnings)
    def test_untrusted_and_hidden(self):
        for src,target in [('龙纹兄','无名器'),('建造速度','未揭示'),('研究速度','研究速皮'),('+0.41%','+41')]:
            result=parse([replace(l,text=target) if l.text==src else l for l in card()],image=self.image)
            self.assertTrue(result.items[0].warnings)
    def test_four_rows_and_flat_unit(self):
        rows=card()+[Line('兵营训练容量',1,60,683,190,701),Line('+16',1,390,683,420,701)]
        result=parse(rows,image=Image.new('RGB',(480,865),(125,15,197)))
        i,=result.items
        self.assertEqual((i.quality,i.stats[-1].unit),('史诗',''))
        self.assertTrue(i.complete)
    def test_moving_center(self):
        self.image.paste((220,155,30),(50,570,430,590))
        self.image.paste((20,160,208),(70,755,405,800))
        new=self.image.copy()
        new.paste('white',(150,250,250,350))
        self.assertEqual(monitor_thumbnail(self.image).tobytes(),monitor_thumbnail(new).tobytes())
        new.paste('white',(300,615,400,660))
        self.assertNotEqual(monitor_thumbnail(self.image).tobytes(),monitor_thumbnail(new).tobytes())
