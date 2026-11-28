import ast, unittest
from pathlib import Path
from datetime import date,timedelta
p=Path(__file__).resolve().parents[1]/'backend/full3.py'
tree=ast.parse(p.read_text()); ns={'date':date,'timedelta':timedelta}; exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('schedule_days','compliance')],type_ignores=[]),str(p),'exec'),ns)
class Full(unittest.TestCase):
 def test_cycle(self):
  rows=ns['schedule_days'](date(2026,1,1),28,7,7); self.assertEqual(sum(s=='Trabajo' for _,s in rows),14); self.assertEqual(rows[7][1],'Descanso'); self.assertEqual(rows[14][1],'Trabajo')
 def test_bounds(self):
  with self.assertRaises(ValueError): ns['schedule_days'](date.today(),367,7,7)
 def test_compliance(self):
  self.assertEqual(ns['compliance'](['Contrato','Inducción'],{'contrato'}),[{'documento':'Contrato','cumple':True},{'documento':'Inducción','cumple':False}])
if __name__=='__main__': unittest.main()
