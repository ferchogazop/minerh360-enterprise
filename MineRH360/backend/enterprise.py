import os, io
from flask import g, request, jsonify, send_file
from psycopg2.extras import RealDictCursor
from werkzeug.security import generate_password_hash
from contextlib import contextmanager
import pandas as pd

MODULES = {
 'faenas': ('nombre','mandante','contrato','estado'),
 'turnos': ('trabajador','faena','fecha','jornada','estado'),
 'mantenciones': ('patente','fecha','tipo','estado'),
 'seguridad': ('trabajador','fecha','tipo','estado'),
 'requisitos': ('faena','cargo','documento','estado'),
}

def register(app, connect, init):
    @contextmanager
    def db():
        conn=connect(); conn.autocommit=False
        try:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur: yield cur
        finally: conn.close()
    def schema():
        with db() as c:
            c.execute('CREATE TABLE IF NOT EXISTS operaciones (id BIGSERIAL PRIMARY KEY, empresa_id INTEGER NOT NULL, modulo TEXT NOT NULL, datos JSONB NOT NULL, creado TIMESTAMPTZ DEFAULT now())')
            c.execute('CREATE INDEX IF NOT EXISTS idx_operaciones ON operaciones(empresa_id, modulo, id DESC)')
            c.execute('CREATE TABLE IF NOT EXISTS auditoria (id BIGSERIAL PRIMARY KEY, empresa_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL, accion TEXT NOT NULL, fecha TIMESTAMPTZ DEFAULT now())')
    @app.cli.command('bootstrap')
    def bootstrap():
        init(); schema()
        user=os.environ['BOOTSTRAP_USER']; password=os.environ['BOOTSTRAP_PASSWORD']
        if len(password)<12: raise ValueError('Contraseña mínima: 12 caracteres')
        with db() as c:
            c.execute('SELECT id FROM usuarios WHERE username=%s',(user,))
            if c.fetchone(): print('Usuario existente; no se modificó'); return
            c.execute('INSERT INTO empresas(nombre) VALUES (%s) RETURNING id',('Empresa Demo',)); eid=c.fetchone()['id']
            c.execute('INSERT INTO usuarios(empresa_id,username,nombre_real,password,rol) VALUES (%s,%s,%s,%s,%s)',(eid,user,'Administrador',generate_password_hash(password),'Admin'))
        print('Empresa de prueba creada')
    @app.after_request
    def audit(response):
        if getattr(g,'user',None) and request.method in ('POST','PUT','DELETE') and response.status_code<400:
            try:
                schema()
                with db() as c: c.execute('INSERT INTO auditoria(empresa_id,usuario_id,accion) VALUES (%s,%s,%s)',(g.user['empresa_id'],g.user['id'],request.method+' '+str(request.url_rule)))
            except Exception: app.logger.exception('Error de auditoría')
        return response
    @app.route('/api/operaciones/<modulo>',methods=['GET','POST'])
    def operaciones(modulo):
        if modulo not in MODULES: return jsonify(error='Módulo inválido'),404
        schema(); eid=g.user['empresa_id']
        with db() as c:
            if request.method=='POST':
                from psycopg2.extras import Json
                body=request.get_json(silent=True) or {}; data={k:str(body.get(k,'')).strip()[:300] for k in MODULES[modulo]}
                if not all(data.values()): return jsonify(error='Completa todos los campos'),400
                c.execute('INSERT INTO operaciones(empresa_id,modulo,datos) VALUES (%s,%s,%s) RETURNING id',(eid,modulo,Json(data)))
                return jsonify(id=c.fetchone()['id']),201
            page=max(1,request.args.get('page',1,type=int)); c.execute('SELECT id,datos FROM operaciones WHERE empresa_id=%s AND modulo=%s ORDER BY id DESC LIMIT 25 OFFSET %s',(eid,modulo,(page-1)*25)); return jsonify(c.fetchall())
    @app.route('/api/operaciones/<modulo>/<int:id>',methods=['DELETE'])
    def borrar_operacion(modulo,id):
        schema()
        with db() as c: c.execute('DELETE FROM operaciones WHERE empresa_id=%s AND modulo=%s AND id=%s',(g.user['empresa_id'],modulo,id)); return jsonify(ok=bool(c.rowcount))
    @app.route('/api/enterprise/resumen')
    def resumen():
        eid=g.user['empresa_id']; schema()
        with db() as c:
            result={}
            for table in ('trabajadores','vehiculos','documentos','documentos_vehiculos'):
                c.execute(f'SELECT count(*) AS n FROM {table} WHERE empresa_id=%s',(eid,)); result[table]=c.fetchone()['n']
            c.execute('SELECT modulo,count(*) AS n FROM operaciones WHERE empresa_id=%s GROUP BY modulo',(eid,)); result['operaciones']=c.fetchall()
            return jsonify(result)
    @app.route('/api/enterprise/auditoria')
    def auditoria():
        if g.user['rol'] not in ('Admin','SuperAdmin'): return jsonify(error='Sin permiso'),403
        schema()
        with db() as c: c.execute('SELECT usuario_id,accion,fecha FROM auditoria WHERE empresa_id=%s ORDER BY id DESC LIMIT 100',(g.user['empresa_id'],)); return jsonify(c.fetchall())
    @app.route('/api/enterprise/exportar')
    def exportar():
        schema()
        with db() as c: c.execute('SELECT modulo,datos,creado::text FROM operaciones WHERE empresa_id=%s ORDER BY id DESC LIMIT 10000',(g.user['empresa_id'],)); rows=c.fetchall()
        out=io.BytesIO(); pd.DataFrame([dict(modulo=r['modulo'],creado=r['creado'],**{k:("'"+v if v.startswith(('=','+','-','@')) else v) for k,v in r['datos'].items()}) for r in rows]).to_excel(out,index=False); out.seek(0); return send_file(out,download_name='operaciones.xlsx',as_attachment=True)
    from pathlib import Path
    from flask import send_from_directory
    frontend = Path(__file__).resolve().parent.parent / 'frontend'
    @app.route('/<path:asset>')
    def frontend_asset(asset):
        if asset.startswith('api/'): return jsonify(error='Ruta no encontrada'),404
        return send_from_directory(frontend, asset)
