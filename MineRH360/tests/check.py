import ast, pathlib, subprocess, re
root=pathlib.Path(__file__).resolve().parents[1]
for p in (root/'backend').glob('*.py'): ast.parse(p.read_text()); print('Python OK',p.name)
for p in (root/'frontend/js').glob('*.js'): subprocess.run(['node','--check',str(p)],check=True); print('JS OK',p.name)
