import tempfile,unittest
from pathlib import Path
from common import save,load,WORK
from evaluate_pair import differences

class IntegrityTests(unittest.TestCase):
 def test_summed_counter_denominator(self):
  before=[dict(cases={'a':dict(kernel=100,user=200),'b':dict(kernel=900,user=800)})]
  after=[dict(cases={'a':dict(kernel=200,user=200),'b':dict(kernel=810,user=800)})]
  self.assertAlmostEqual(differences(before,after,['a','b'],'kernel')[0],1.0)
  self.assertAlmostEqual(differences(before,after,['a','b'],'total')[0],.5)
 def test_immutable_record_cannot_be_replaced(self):
  WORK.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=WORK) as t:
   p=Path(t)/'evidence.json';save(p,{'accepted':1});save(p,{'accepted':1})
   with self.assertRaises(ValueError):save(p,{'accepted':2})
   self.assertEqual(load(p),{'accepted':1})
 def test_nonfinite_value_is_never_published(self):
  WORK.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=WORK) as t:
   p=Path(t)/'evidence.json'
   with self.assertRaises(ValueError):save(p,{'bad':float('nan')})
   self.assertFalse(p.exists());self.assertEqual(list(Path(t).iterdir()),[])
if __name__=='__main__':unittest.main()
