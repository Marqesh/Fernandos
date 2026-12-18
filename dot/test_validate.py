import copy, json, unittest
from pathlib import Path
from validate import build
def read(p): return json.loads(Path(p).read_text())
class Tests(unittest.TestCase):
    def setUp(self):
        self.base=read('data/peloton-feed.json')
        self.maps=read('dot/road-mappings.json')
        self.obs=read('dot/data/fixture-uae-2027.json')
    def test_preliminary(self):
        result=build(self.base,self.maps,self.obs)
        race=result['races'][1]
        self.assertEqual(race['startlist']['status'],'not_published')
        self.assertEqual(race['pcs_observation']['startlist']['count'],18)
        self.assertEqual(len(result['races']),30)
        self.assertEqual(race['start_date'],self.base['races'][1]['start_date'])
    def test_wrong_year(self):
        self.obs['races'][0]['year']=2026
        with self.assertRaises(ValueError): build(self.base,self.maps,self.obs)
    def test_wrong_slug(self):
        self.obs['races'][0]['startlist']['source']='https://www.procyclingstats.com/race/giro-d-italia/2027/startlist'
        with self.assertRaises(ValueError): build(self.base,self.maps,self.obs)
    def test_count(self):
        self.obs['races'][0]['startlist']['count']=19
        with self.assertRaises(ValueError): build(self.base,self.maps,self.obs)
    def test_duplicate(self):
        s=self.obs['races'][0]['startlist']
        s['teams'][0]['riders']*=2;s['count']+=1
        with self.assertRaises(ValueError): build(self.base,self.maps,self.obs)
    def test_production_unchanged(self):
        b=copy.deepcopy(self.base);build(self.base,self.maps,self.obs)
        self.assertEqual(b,self.base)
    def test_published_existing(self):
        self.base['races'][1]['startlist']['status']='published'
        self.base['races'][1]['startlist']['riders']=[{'name':'existing'}]
        out=build(self.base,self.maps,self.obs)
        self.assertEqual(out['races'][1]['startlist'],self.base['races'][1]['startlist'])
    def test_empty_observation(self):
        self.obs['races']=[]
        out=build(self.base,self.maps,self.obs)
        self.assertEqual(out['races'],self.base['races'])
