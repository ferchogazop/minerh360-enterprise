import ast, unittest
from pathlib import Path
from datetime import date
source=Path(__file__).resolve().parents[1]/'backend'/'enterprise.py'
tree=ast.parse(source.read_text())
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='validate' or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('MODULES','OPTIONAL') for t in n.targets)]
ns={'date':date};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),ns)
class Validation(unittest.TestCase):
 def test_contract(self):
  d=dict(nombre='Demo',faena='Demo',mandante='Demo',fecha_inicio='2026-01-01',fecha_fin='2026-12-31',estado='Activo');self.assertEqual(ns['validate']('contratos',d),d)
  d['fecha_fin']='2025-01-01'
  with self.assertRaises(ValueError):ns['validate']('contratos',d)
 def test_missing(self):
  with self.assertRaises(ValueError):ns['validate']('acreditaciones',{})
 def test_date(self):
  with self.assertRaises(ValueError):ns['validate']('acciones',dict(faena='Demo',fecha_fin='2026-02-30',estado='Pendiente'))
if __name__=='__main__':unittest.main()
