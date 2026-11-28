import os, io
from datetime import date, timedelta
from contextlib import contextmanager
from flask import g, request, jsonify, send_file, send_from_directory, redirect
from psycopg2.extras import RealDictCursor, Json
from werkzeug.security import generate_password_hash
from pathlib import Path
import pandas as pd

MODULES = {
 'inventario': ('codigo','nombre','unidad','cantidad','estado'),
 'entregas': ('trabajador','codigo','cantidad','fecha','tipo','estado'),
 'riesgos': ('faena','actividad','peligro','nivel','control','responsable','estado'),
 'faenas': ('nombre','mandante','contrato','estado','ubicacion','responsable'),
 'contratos': ('nombre','faena','mandante','fecha_inicio','fecha_fin','estado'),
 'turnos': ('trabajador','faena','fecha','jornada','estado'),
 'asistencia': ('trabajador','faena','fecha','entrada','salida','estado'),
 'mantenciones': ('patente','fecha','tipo','estado','kilometraje'),
 'seguridad': ('trabajador','fecha','tipo','estado','observacion'),
 'requisitos': ('faena','cargo','documento','estado'),
 'salud': ('trabajador','tipo','fecha','fecha_fin','estado'),
 'acreditaciones': ('trabajador','faena','fecha','fecha_fin','estado','observacion'),
 'incidentes': ('faena','fecha','tipo','responsable','estado','observacion'),
 'capacitaciones': ('trabajador','tipo','fecha','fecha_fin','estado'),
 'acciones': ('faena','responsable','fecha_fin','estado','observacion'),
 'inspecciones': ('faena','fecha','responsable','estado','observacion'),
}
OPTIONAL={'ubicacion','responsable','kilometraje','observacion','salida'}

def validate(modulo, body):
    if not isinstance(body,dict): raise ValueError('Formato inválido')
    data={}
    for k in MODULES[modulo]:
        v=body.get(k,'')
        if not isinstance(v,str) or len(v)>300: raise ValueError('Campo inválido: '+k)
        v=v.strip()
        if not v and k not in OPTIONAL: raise ValueError('Completa '+k)
        if v and k.startswith('fecha'): date.fromisoformat(v)
        if v and k in ('entrada','salida'):
            from datetime import time
            time.fromisoformat(v)
        if v and k=='cantidad' and (not v.isdigit() or not 0<=int(v)<=1000000): raise ValueError('Cantidad inválida')
        if v and k=='kilometraje' and (not v.isdigit() or int(v)>100000000): raise ValueError('Kilometraje inválido')
        data[k]=v
    if data.get('fecha_inicio') and data.get('fecha_fin') and data['fecha_fin']<data['fecha_inicio']: raise ValueError('Fechas fuera de orden')
    if data.get('fecha_fin') and data.get('fecha') and data['fecha_fin']<data['fecha']: raise ValueError('Fechas fuera de orden')
    return data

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
            c.execute('ALTER TABLE operaciones ADD COLUMN IF NOT EXISTS actualizado TIMESTAMPTZ DEFAULT now()')
            c.execute('CREATE INDEX IF NOT EXISTS idx_operaciones ON operaciones(empresa_id, modulo, id DESC)')
            c.execute('CREATE TABLE IF NOT EXISTS auditoria (id BIGSERIAL PRIMARY KEY, empresa_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL, accion TEXT NOT NULL, fecha TIMESTAMPTZ DEFAULT now())')
            c.execute('CREATE INDEX IF NOT EXISTS idx_auditoria_empresa ON auditoria(empresa_id,id DESC)')
    def audit(c, action):
        c.execute('INSERT INTO auditoria(empresa_id,usuario_id,accion) VALUES (%s,%s,%s)',(g.user['empresa_id'],g.user['id'],action))
    def admin(): return g.user['rol'] in ('Admin','SuperAdmin')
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
    @app.after_request
    def legacy_audit(response):
        if getattr(g,'user',None) and request.method in ('POST','PUT','DELETE') and response.status_code<400 and not request.path.startswith(('/api/operaciones/','/api/enterprise/')):
            try:
                with db() as c: audit(c,request.method+' '+str(request.url_rule))
            except Exception: app.logger.exception('Error de auditoría')
        return response
    @app.route('/api/operaciones/<modulo>',methods=['GET','POST'])
    def operaciones(modulo):
        if modulo not in MODULES: return jsonify(error='Módulo inválido'),404
        eid=g.user['empresa_id']
        with db() as c:
            if request.method=='POST':
                if not admin(): return jsonify(error='Sin permiso'),403
                if modulo=='entregas': return jsonify(error='Usa herramientas integradas para movimientos'),400
                try: data=validate(modulo,request.get_json(silent=True))
                except ValueError as e: return jsonify(error=str(e)),400
                c.execute('INSERT INTO operaciones(empresa_id,modulo,datos) VALUES (%s,%s,%s) RETURNING id',(eid,modulo,Json(data)))
                id=c.fetchone()['id']; audit(c,f'Crear {modulo} #{id}'); return jsonify(id=id),201
            page=min(100000,max(1,request.args.get('page',1,type=int))); q=request.args.get('q','')[:150]
            args=(eid,modulo,'%'+q+'%')
            where='empresa_id=%s AND modulo=%s AND datos::text ILIKE %s'
            c.execute('SELECT count(*) AS n FROM operaciones WHERE '+where,args); total=c.fetchone()['n']
            c.execute('SELECT id,datos FROM operaciones WHERE '+where+' ORDER BY id DESC LIMIT 25 OFFSET %s',args+((page-1)*25,)); rows=c.fetchall()
            if request.args.get('format')=='paged': return jsonify(items=rows,total=total,page=page,limit=25)
            return jsonify(rows)
    @app.route('/api/operaciones/<modulo>/<int:id>',methods=['PUT','DELETE'])
    def modificar(modulo,id):
        if modulo not in MODULES: return jsonify(error='Módulo inválido'),404
        if not admin(): return jsonify(error='Sin permiso'),403
        if modulo=='entregas': return jsonify(error='Historial de movimientos no editable'),400
        with db() as c:
            args=(g.user['empresa_id'],modulo,id)
            if request.method=='PUT':
                try: data=validate(modulo,request.get_json(silent=True))
                except ValueError as e: return jsonify(error=str(e)),400
                c.execute('UPDATE operaciones SET datos=%s, actualizado=now() WHERE empresa_id=%s AND modulo=%s AND id=%s',(Json(data),)+args)
            else: c.execute('DELETE FROM operaciones WHERE empresa_id=%s AND modulo=%s AND id=%s',args)
            if not c.rowcount: return jsonify(error='Registro no encontrado'),404
            audit(c,f'{request.method} {modulo} #{id}'); return jsonify(ok=True)
    @app.route('/api/enterprise/resumen')
    def resumen():
        eid=g.user['empresa_id']
        with db() as c:
            result={}
            for table in ('trabajadores','vehiculos','documentos','documentos_vehiculos'):
                c.execute(f'SELECT count(*) AS n FROM {table} WHERE empresa_id=%s',(eid,)); result[table]=c.fetchone()['n']
            c.execute('SELECT modulo,count(*) AS n FROM operaciones WHERE empresa_id=%s GROUP BY modulo',(eid,)); result['operaciones']=c.fetchall()
            c.execute('SELECT estado,count(*) AS n FROM documentos WHERE empresa_id=%s GROUP BY estado',(eid,)); result['estados']=c.fetchall()
            return jsonify(result)
    @app.route('/api/enterprise/indicadores')
    def indicadores():
        eid=g.user['empresa_id']
        with db() as c:
            c.execute("SELECT modulo, COALESCE(datos->>'estado','Sin estado') AS estado, count(*) AS total FROM operaciones WHERE empresa_id=%s GROUP BY 1,2 ORDER BY 1,2",(eid,))
            estados=c.fetchall()
            c.execute("SELECT modulo, datos->>'fecha_fin' AS vencimiento, datos FROM operaciones WHERE empresa_id=%s AND datos->>'fecha_fin' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND datos->>'fecha_fin' <= %s ORDER BY 2 LIMIT 100",(eid,(date.today()+timedelta(days=30)).isoformat()))
            return jsonify(estados=estados,vencimientos=c.fetchall())

    @app.route('/api/enterprise/auditoria')
    def auditoria():
        if not admin(): return jsonify(error='Sin permiso'),403
        with db() as c: c.execute('SELECT usuario_id,accion,fecha FROM auditoria WHERE empresa_id=%s ORDER BY id DESC LIMIT 100',(g.user['empresa_id'],)); return jsonify(c.fetchall())
    @app.route('/api/enterprise/exportar')
    def exportar():
        modulo=request.args.get('modulo',''); args=[g.user['empresa_id']]; where='empresa_id=%s'
        if modulo:
            if modulo not in MODULES: return jsonify(error='Módulo inválido'),400
            where+=' AND modulo=%s'; args.append(modulo)
        with db() as c: c.execute('SELECT modulo,datos,creado::text FROM operaciones WHERE '+where+' ORDER BY id DESC LIMIT 10000',args); rows=c.fetchall()
        out=io.BytesIO(); pd.DataFrame([dict(modulo=r['modulo'],creado=r['creado'],**{k:("'"+str(v) if str(v).lstrip().startswith(('=','+','-','@')) else str(v)) for k,v in r['datos'].items()}) for r in rows]).to_excel(out,index=False); out.seek(0); return send_file(out,download_name='operaciones.xlsx',as_attachment=True)
    @app.cli.command('seed-demo')
    def seed_demo():
        if os.getenv('ALLOW_DEMO_SEED')!='yes': raise RuntimeError('Habilita ALLOW_DEMO_SEED=yes solo en Neon experimental')
        eid=int(os.environ['DEMO_EMPRESA_ID']); n=min(1000,max(1,int(os.getenv('DEMO_COUNT','100'))))
        with db() as c:
            c.execute('SELECT nombre FROM empresas WHERE id=%s',(eid,)); row=c.fetchone()
            if not row or row['nombre']!='Empresa Demo': raise RuntimeError('Solo Empresa Demo')
            c.execute('SELECT pg_advisory_xact_lock(%s)',(eid,))
            for i in range(1,n+1):
                rut=f'DEMO-{i:05d}'; c.execute('INSERT INTO trabajadores(empresa_id,rut,nombre,cargo,area) SELECT %s,%s,%s,%s,%s WHERE NOT EXISTS(SELECT 1 FROM trabajadores WHERE empresa_id=%s AND rut=%s)',(eid,rut,f'Persona ficticia {i}','Operador','Demo',eid,rut))
            for i in range(1,min(n,150)+1):
                p=f'DEMO{i:04d}'; c.execute('INSERT INTO vehiculos(empresa_id,patente,marca,modelo) SELECT %s,%s,%s,%s WHERE NOT EXISTS(SELECT 1 FROM vehiculos WHERE empresa_id=%s AND patente=%s)',(eid,p,'Demo','Ficticio',eid,p))
            for i in range(1,6):
                data={'nombre':f'Faena Demo {i}','mandante':'Mandante ficticio','contrato':f'DEMO-{i}','estado':'Activo','ubicacion':'Demo','responsable':'Demo'}
                c.execute("INSERT INTO operaciones(empresa_id,modulo,datos) SELECT %s,'faenas',%s WHERE NOT EXISTS(SELECT 1 FROM operaciones WHERE empresa_id=%s AND modulo='faenas' AND datos->>'nombre'=%s)",(eid,Json(data),eid,data['nombre']))
        print('Datos ficticios creados; sin archivos ni usuarios adicionales')
    from demo31 import register_demo
    register_demo(app, db)
    from full3 import register_full
    register_full(app, db, audit, admin)
    frontend=Path(__file__).resolve().parent.parent/'frontend'
    @app.route('/<path:asset>')
    def frontend_asset(asset):
        if asset.startswith('api/'): return jsonify(error='Ruta no encontrada'),404
        return send_from_directory(frontend,asset)
