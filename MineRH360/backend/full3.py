"""Enterprise 3.0: integrated workflows, additive schema only."""
from datetime import date, timedelta
import io, os, secrets, hashlib
from flask import g, request, jsonify, send_file
from psycopg2.extras import Json
from werkzeug.security import check_password_hash, generate_password_hash


def schedule_days(start, days, on, off):
    if not 1 <= days <= 366 or not 1 <= on <= 31 or not 1 <= off <= 31:
        raise ValueError('Rango de turnos inválido')
    return [(start+timedelta(days=i), 'Trabajo' if i%(on+off)<on else 'Descanso') for i in range(days)]


def compliance(required, valid):
    return [{'documento': x, 'cumple': x.casefold().strip() in valid} for x in sorted(set(required))]


def register_full(app, db, audit, admin):
    @app.route('/api/full/catalogo')
    def full_catalog():
        with db() as c:
            eid=g.user['empresa_id']; out={}
            for table,fields in [('trabajadores','rut,nombre,cargo'),('vehiculos','patente,marca,modelo')]:
                c.execute(f'SELECT {fields} FROM {table} WHERE empresa_id=%s ORDER BY 1 LIMIT 5000',(eid,)); out[table]=c.fetchall()
            c.execute("SELECT DISTINCT datos->>'nombre' AS nombre FROM operaciones WHERE empresa_id=%s AND modulo='faenas' ORDER BY 1",(eid,)); out['faenas']=[r['nombre'] for r in c.fetchall() if r['nombre']]
            return jsonify(out)

    @app.route('/api/full/acreditacion')
    def full_compliance():
        eid=g.user['empresa_id']; faena=request.args.get('faena',''); rut=request.args.get('rut','')
        with db() as c:
            c.execute('SELECT rut,nombre,cargo,categoria FROM trabajadores WHERE empresa_id=%s AND rut=%s',(eid,rut)); worker=c.fetchone()
            if not worker: return jsonify(error='Trabajador no encontrado'),404
            c.execute("SELECT datos FROM operaciones WHERE empresa_id=%s AND modulo='requisitos' AND datos->>'faena'=%s",(eid,faena)); rules=[r['datos'] for r in c.fetchall()]
            required=[r['documento'] for r in rules if r.get('cargo','').casefold() in ('todos','*',(worker['cargo'] or '').casefold()) and r.get('estado','').casefold() in ('activo','vigente','obligatorio')]
            c.execute("SELECT tipo,fecha_emision,fecha_vencimiento FROM documentos WHERE empresa_id=%s AND split_part(trabajador,' - ',1)=%s AND estado IN ('Vigente','Por vencer')",(eid,rut)); valid=set()
            for r in c.fetchall():
                try:
                    if date.fromisoformat(r['fecha_emision'])<=date.today()<=date.fromisoformat(r['fecha_vencimiento']): valid.add(r['tipo'].casefold().strip())
                except (ValueError,TypeError): pass
            checks=compliance(required,valid); return jsonify(trabajador=worker['nombre'],requisitos=checks,estado='Sin requisitos configurados' if not checks else 'Cumplimiento documental' if all(x['cumple'] for x in checks) else 'Pendiente',porcentaje=round(100*sum(x['cumple'] for x in checks)/len(checks)) if checks else None)

    @app.route('/api/full/turnos',methods=['POST'])
    def full_schedule():
        b=request.get_json(silent=True) or {}; eid=g.user['empresa_id']
        try:
            rut=b['rut']; faena=b['faena']; start=date.fromisoformat(b['inicio']); on=int(b['trabajo']); off=int(b['descanso']); days=int(b['dias']); rows=schedule_days(start,days,on,off)
        except (ValueError,KeyError,TypeError): return jsonify(error='Datos de calendario inválidos'),400
        with db() as c:
            c.execute('SELECT 1 FROM trabajadores WHERE empresa_id=%s AND rut=%s',(eid,rut))
            if not c.fetchone(): return jsonify(error='Trabajador inexistente'),404
            c.execute("SELECT 1 FROM operaciones WHERE empresa_id=%s AND modulo='faenas' AND datos->>'nombre'=%s",(eid,faena))
            if not c.fetchone(): return jsonify(error='Faena inexistente'),404
            c.execute('SELECT pg_advisory_xact_lock(%s)',(eid,)); n=0
            for day,state in rows:
                data=dict(trabajador=rut,faena=faena,fecha=day.isoformat(),jornada=f'{on}x{off}',estado=state)
                c.execute("INSERT INTO operaciones(empresa_id,modulo,datos) SELECT %s,'turnos',%s WHERE NOT EXISTS(SELECT 1 FROM operaciones WHERE empresa_id=%s AND modulo='turnos' AND datos->>'trabajador'=%s AND datos->>'fecha'=%s)",(eid,Json(data),eid,rut,day.isoformat())); n+=c.rowcount
            audit(c,f'Generar calendario: {n} turnos'); return jsonify(creados=n,omitidos=days-n)

    @app.route('/api/full/alertas')
    def full_alerts():
        with db() as c:
            out=[]; eid=g.user['empresa_id']
            for table,owner in [('documentos','trabajador'),('documentos_vehiculos','vehiculo_patente')]:
                c.execute(f'SELECT id,{owner} AS titular,tipo,fecha_vencimiento FROM {table} WHERE empresa_id=%s',(eid,))
                for r in c.fetchall():
                    try: days=(date.fromisoformat(r['fecha_vencimiento'])-date.today()).days
                    except (ValueError,TypeError): continue
                    if days<=30: out.append(dict(r,origen=table,dias=days))
            return jsonify(sorted(out,key=lambda r:r['dias'])[:500])

    @app.route('/api/full/reporte.pdf')
    def full_pdf():
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib import colors
        with db() as c:
            eid=g.user['empresa_id']; rows=[['Módulo','Registros']]
            for table in ('trabajadores','vehiculos','documentos','documentos_vehiculos'):
                c.execute(f'SELECT count(*) AS n FROM {table} WHERE empresa_id=%s',(eid,)); rows.append([table,str(c.fetchone()['n'])])
            c.execute('SELECT modulo,count(*) AS n FROM operaciones WHERE empresa_id=%s GROUP BY modulo ORDER BY modulo',(eid,)); rows.extend([[r['modulo'],str(r['n'])] for r in c.fetchall()])
        out=io.BytesIO(); styles=getSampleStyleSheet(); table=Table(rows,repeatRows=1,colWidths=[300,100]); table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#12334b')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#edf3f6')]),('BOTTOMPADDING',(0,0),(-1,-1),9)])); SimpleDocTemplate(out).build([Paragraph('MineRH 360 | Informe operacional',styles['Title']),Paragraph(date.today().isoformat(),styles['Normal']),Spacer(1,16),table]); out.seek(0); return send_file(out,download_name='informe-operacional.pdf',as_attachment=True)

    @app.route('/api/full/password',methods=['POST'])
    def full_password():
        b=request.get_json(silent=True) or {}; old=b.get('actual'); new=b.get('nueva')
        if not isinstance(old,str) or not isinstance(new,str) or not 12<=len(new)<=128: return jsonify(error='Contraseña nueva: 12 a 128 caracteres'),400
        with db() as c:
            c.execute('SELECT password FROM usuarios WHERE id=%s FOR UPDATE',(g.user['id'],)); r=c.fetchone()
            if not r or not check_password_hash(r['password'],old): return jsonify(error='Contraseña actual incorrecta'),400
            c.execute('UPDATE usuarios SET password=%s, session_version=session_version+1 WHERE id=%s',(generate_password_hash(new),g.user['id'])); audit(c,'Cambio de contraseña'); return jsonify(ok=True)

    @app.route('/api/full/logout',methods=['POST'])
    def full_logout():
        with db() as c:
            c.execute('UPDATE usuarios SET session_version=session_version+1 WHERE id=%s',(g.user['id'],)); return jsonify(ok=True)

    @app.route('/api/full/stock',methods=['POST'])
    def full_stock():
        b=request.get_json(silent=True) or {}; eid=g.user['empresa_id']
        try:
            code=b['codigo'].strip(); rut=b['rut'].strip(); qty=int(b['cantidad']); kind=b['tipo'];
            if not code or not rut or not 1<=qty<=1000000 or kind not in ('Entrega','Devolución'): raise ValueError()
        except (ValueError,TypeError,KeyError,AttributeError): return jsonify(error='Movimiento inválido'),400
        with db() as c:
            c.execute('SELECT 1 FROM trabajadores WHERE empresa_id=%s AND rut=%s',(eid,rut))
            if not c.fetchone(): return jsonify(error='Trabajador inexistente'),404
            c.execute("SELECT id,datos FROM operaciones WHERE empresa_id=%s AND modulo='inventario' AND datos->>'codigo'=%s FOR UPDATE",(eid,code)); rows=c.fetchall()
            if len(rows)!=1: return jsonify(error='Código inexistente o duplicado'),409
            item=rows[0]; data=item['datos']; current=int(data['cantidad']); balance=current+qty if kind=='Devolución' else current-qty
            if balance<0 or balance>1000000: return jsonify(error='Saldo fuera de rango'),409
            if kind=='Devolución':
                c.execute("SELECT datos FROM operaciones WHERE empresa_id=%s AND modulo='entregas' AND datos->>'trabajador'=%s AND datos->>'codigo'=%s",(eid,rut,code)); outstanding=sum(int(x['datos']['cantidad'])*(1 if x['datos']['tipo']=='Entrega' else -1) for x in c.fetchall())
                if qty>outstanding: return jsonify(error='Devolución supera entregas pendientes'),409
            data['cantidad']=str(balance); c.execute('UPDATE operaciones SET datos=%s,actualizado=now() WHERE id=%s AND empresa_id=%s',(Json(data),item['id'],eid)); movement=dict(trabajador=rut,codigo=code,cantidad=str(qty),fecha=date.today().isoformat(),tipo=kind,estado='Confirmado'); c.execute("INSERT INTO operaciones(empresa_id,modulo,datos) VALUES (%s,'entregas',%s)",(eid,Json(movement))); audit(c,f'Movimiento de inventario {kind} {code}'); return jsonify(saldo=balance)
