"""Explicit, repeatable demo seed. Never runs automatically."""
from datetime import date,timedelta
from io import BytesIO
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
import os

def pdf_demo(title, owner, issued, expires):
    out=BytesIO(); styles=getSampleStyleSheet()
    rows=[['Titular / referencia',owner],['Emisión',str(issued)],['Vencimiento',str(expires)],['Responsable','Equipo ficticio MineRH']]
    table=Table(rows,colWidths=[145,300]); table.setStyle(TableStyle([('BACKGROUND',(0,0),(0,-1),colors.HexColor('#e5eef4')),('BOTTOMPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),12),('GRID',(0,0),(-1,-1),.5,colors.lightgrey)]))
    SimpleDocTemplate(out).build([Paragraph('MINE RH 360 / ENTORNO DEMO',styles['Title']),Paragraph('DOCUMENTO FICTICIO - SIN VALIDEZ',styles['Heading2']),Spacer(1,20),Paragraph(title,styles['Heading1']),Spacer(1,15),table,Spacer(1,24),Paragraph('Ejemplo para pruebas de visualización y descarga. No acredita identidad, aptitud, autorización ni relación contractual real.',styles['BodyText'])]); return out.getvalue()

def register_demo(app,db):
    from psycopg2.extras import Json
    @app.cli.command('seed-demo-full')
    def seed():
        from app import s3_client,R2_BUCKET_NAME
        if os.getenv('ALLOW_DEMO_SEED')!='yes': raise RuntimeError('Habilita ALLOW_DEMO_SEED=yes exclusivamente en Enterprise de pruebas')
        eid=int(os.environ['DEMO_EMPRESA_ID']); bucket=os.environ['DEMO_EXPECTED_BUCKET']
        if not s3_client or bucket!=R2_BUCKET_NAME: raise RuntimeError('Bucket demo no coincide')
        today=date.today(); issued=today-timedelta(days=90); count=0
        with db() as c:
            c.execute('SELECT nombre FROM empresas WHERE id=%s',(eid,)); row=c.fetchone()
            if not row or row['nombre']!='Empresa Demo': raise RuntimeError('Solo Empresa Demo')
            c.execute('SELECT pg_advisory_xact_lock(%s)',(eid,))
            def op(module,data,key):
                c.execute('INSERT INTO operaciones(empresa_id,modulo,datos) SELECT %s,%s,%s WHERE NOT EXISTS(SELECT 1 FROM operaciones WHERE empresa_id=%s AND modulo=%s AND datos @> %s)',(eid,module,Json(data),eid,module,Json(key)))
            def doc(table,field,owner,kind,ref,offset):
                nonlocal count
                key=f'demo31-{eid}-{ref}.pdf'; end=today+timedelta(days=offset); state='Vencido' if offset<0 else 'Por vencer' if offset<=30 else 'Vigente'
                c.execute(f'SELECT 1 FROM {table} WHERE empresa_id=%s AND nombre=%s',(eid,key))
                if c.fetchone(): return
                s3_client.put_object(Bucket=bucket,Key=key,Body=pdf_demo(kind,owner,issued,end),ContentType='application/pdf')
                cols=f'empresa_id,{field},nombre,tipo,fecha_emision,fecha_vencimiento,estado'; args=[eid,owner,key,kind,str(issued),str(end),state]
                if table=='documentos': cols+=',responsable'; args+=['Equipo Demo']
                c.execute(f'INSERT INTO {table} ({cols}) VALUES ({",".join(["%s"]*len(args))})',args); count+=1
            for i in range(1,4):
                f=f'DEMO31 Faena {i}'; contract=f'DEMO31 Contrato {i}'
                op('faenas',dict(nombre=f,mandante='Mandante ficticio',contrato=contract,estado='Activo',ubicacion='Norte demo',responsable='Equipo Demo'),{'nombre':f})
                op('contratos',dict(nombre=contract,faena=f,mandante='Mandante ficticio',fecha_inicio=str(issued),fecha_fin=str(today+timedelta(days=180)),estado='Activo'),{'nombre':contract})
                for kind in ['Contrato','Inducción','Certificado de capacitación']:
                    op('requisitos',dict(faena=f,cargo='Todos',documento=kind,estado='Activo'),dict(faena=f,cargo='Todos',documento=kind))
            for i in range(1,13):
                rut=f'D31-{i:03}'; name=f'Persona ficticia {i:02}'; f=f'DEMO31 Faena {(i-1)%3+1}'
                c.execute('INSERT INTO trabajadores(empresa_id,rut,nombre,cargo,area,tipo_jornada) SELECT %s,%s,%s,%s,%s,%s WHERE NOT EXISTS(SELECT 1 FROM trabajadores WHERE empresa_id=%s AND rut=%s)',(eid,rut,name,['Operador','Electromecánico','Administrativo'][i%3],f,'7x7',eid,rut))
                for j,kind in enumerate(['Contrato','Inducción','Certificado de capacitación']): doc('documentos','trabajador',rut+' - '+name,kind,f'personal-{i}-{j}',[-5,15,120,180][(i+j)%4])
                op('turnos',dict(trabajador=rut,faena=f,fecha=str(today),jornada='7x7',estado='Trabajo'),dict(trabajador=rut,fecha=str(today)))
            for i in range(1,7):
                p=f'D31V{i:02}'; c.execute('INSERT INTO vehiculos(empresa_id,patente,marca,modelo,tipo_vehiculo) SELECT %s,%s,%s,%s,%s WHERE NOT EXISTS(SELECT 1 FROM vehiculos WHERE empresa_id=%s AND patente=%s)',(eid,p,'Demo','Unidad ficticia','Camioneta',eid,p))
                for j,kind in enumerate(['Permiso de circulación','Revisión técnica']): doc('documentos_vehiculos','vehiculo_patente',p,kind,f'flota-{i}-{j}',[10,120,-3][(i+j)%3])
                op('mantenciones',dict(patente=p,fecha=str(today),tipo='Preventiva',estado='Programada',kilometraje='12000'),dict(patente=p,fecha=str(today)))
        print(f'Demo: {count} nuevos PDFs; registros existentes conservados')
