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

FAENAS = ['DEMO32 Cobre Andino - Norte', 'DEMO32 Solar del Desierto - Sur']
ROLES = [('Administrador de contrato',1,1),('Supervisor de terreno',2,1),('Prevencionista',1,1),('Electromecánico M1',4,4),('Soldador estructural',4,1),('Maestro eléctrico',2,3),('Maestro mecánico',3,1),('Operador de maquinaria',3,1),('Ayudante',3,2),('Administrativo',1,1)]
PERSONAL = ['Contrato','Examen Ocupacional','Inducción','Certificado de capacitación','Ficha de identificación','Registro de entrega de EPP','Certificado de competencias','Acreditación interna']
FLOTA = ['Permiso de Circulación','Seguro Obligatorio','Revisión Técnica','Certificado de Gases','Certificado de Mantención']

def workers():
    for site in range(2):
        i=0
        for role,*counts in ROLES:
            for _ in range(counts[site]):
                i+=1
                yield site, i, f'D32-{site+1}-{i:02}', f'Persona Demo {site+1}-{i:02}', role

def register_demo(app,db):
    from psycopg2.extras import Json
    @app.cli.command('seed-demo-full')
    def seed():
        from app import s3_client,R2_BUCKET_NAME,DATABASE_URL
        from urllib.parse import urlsplit
        if os.getenv('ALLOW_DEMO_SEED')!='yes': raise RuntimeError('Solo entorno Enterprise de pruebas')
        eid=int(os.environ['DEMO_EMPRESA_ID']); bucket=os.environ['DEMO_EXPECTED_BUCKET']
        if not s3_client or bucket!=R2_BUCKET_NAME: raise RuntimeError('Bucket demo no coincide')
        if urlsplit(DATABASE_URL).hostname != os.environ['DEMO_EXPECTED_DB_HOST']: raise RuntimeError('Host Neon demo no coincide')
        today=date.today(); issued=today-timedelta(days=90); count=0
        people=list(workers())
        with db() as c:
            c.execute('SELECT nombre FROM empresas WHERE id=%s',(eid,)); row=c.fetchone()
            if not row or row['nombre']!='Empresa Demo': raise RuntimeError('Solo Empresa Demo')
            c.execute('SELECT pg_advisory_xact_lock(%s)',(eid,))
            def op(module,data,key):
                c.execute('INSERT INTO operaciones(empresa_id,modulo,datos) SELECT %s,%s,%s WHERE NOT EXISTS(SELECT 1 FROM operaciones WHERE empresa_id=%s AND modulo=%s AND datos @> %s)',(eid,module,Json(data),eid,module,Json(key)))
            def doc(table,field,owner,kind,ref,offset):
                nonlocal count
                key=f'demo32-{eid}-{ref}.pdf'; end=today+timedelta(days=offset); state='Vencido' if offset<0 else 'Por vencer' if offset<=30 else 'Vigente'
                c.execute(f'SELECT 1 FROM {table} WHERE empresa_id=%s AND nombre=%s',(eid,key))
                if c.fetchone(): return
                s3_client.put_object(Bucket=bucket,Key=key,Body=pdf_demo(kind,owner,issued,end),ContentType='application/pdf')
                cols=f'empresa_id,{field},nombre,tipo,fecha_emision,fecha_vencimiento,estado'; args=[eid,owner,key,kind,str(issued),str(end),state]
                if table=='documentos': cols+=',responsable'; args+=['Equipo Demo']
                c.execute(f'INSERT INTO {table} ({cols}) VALUES ({",".join(["%s"]*len(args))})',args); count+=1
            for site,f in enumerate(FAENAS):
                contracts=[f'DEMO32 C{site+1}-{j}' for j in (1,2)]
                op('faenas',dict(nombre=f,mandante='Mandante ficticio',contrato=contracts[0],estado='Activo',ubicacion='Atacama demo',responsable='Equipo Demo'),{'nombre':f})
                for contract in contracts:
                    op('contratos',dict(nombre=contract,faena=f,mandante='Mandante ficticio',fecha_inicio=str(issued),fecha_fin=str(today+timedelta(days=180)),estado='Activo'),{'nombre':contract})
                for kind in PERSONAL:
                    op('requisitos',dict(faena=f,cargo='Todos',documento=kind,estado='Activo'),dict(faena=f,cargo='Todos',documento=kind))
                op('inspecciones',dict(faena=f,fecha=str(today),responsable='Equipo Demo',estado='Completada',observacion='Inspección ficticia'),dict(faena=f,fecha=str(today)))
            for site,i,rut,name,role in people:
                f=FAENAS[site]; jornada=['7x7','4x3'][site]
                c.execute('INSERT INTO trabajadores(empresa_id,rut,nombre,cargo,area,tipo_jornada,tipo_contrato,fecha_ingreso) SELECT %s,%s,%s,%s,%s,%s,%s,%s WHERE NOT EXISTS(SELECT 1 FROM trabajadores WHERE empresa_id=%s AND rut=%s)',(eid,rut,name,role,f,jornada,'Plazo fijo',str(issued),eid,rut))
                for j,kind in enumerate(PERSONAL): doc('documentos','trabajador',rut+' - '+name,kind,f'personal-{site}-{i}-{j}',-5 if i%7==0 and j==1 else 15 if i%5==0 and j==2 else 180)
                for d in range(30):
                    day=str(today-timedelta(days=29-d)); on,off=[(7,7),(4,3)][site]; active=(d+i)%(on+off)<on
                    key=dict(trabajador=rut,fecha=day)
                    op('turnos',dict(**key,faena=f,jornada=jornada,estado='Trabajo' if active else 'Descanso'),key)
                    op('asistencia',dict(**key,faena=f,entrada='08:00' if active else '',salida='17:00' if active else '',estado='Presente' if active else 'Descanso'),key)
                for module,kind in [('salud','Examen Ocupacional'),('capacitaciones','Inducción')]:
                    op(module,dict(trabajador=rut,tipo=kind,fecha=str(issued),fecha_fin=str(today+timedelta(days=180)),estado='Vigente'),dict(trabajador=rut,tipo=kind))
            for site,qty in enumerate([7,5]):
                drivers=[x for x in people if x[0]==site]
                for i in range(1,qty+1):
                    p=f'D32{site+1}{i:02}'; driver=drivers[i-1][2]+' - '+drivers[i-1][3]; kind=['Camioneta 4x4','Camión pluma','Minibús'][i%3]
                    c.execute('INSERT INTO vehiculos(empresa_id,patente,marca,modelo,tipo_vehiculo,conductor_asignado) SELECT %s,%s,%s,%s,%s,%s WHERE NOT EXISTS(SELECT 1 FROM vehiculos WHERE empresa_id=%s AND patente=%s)',(eid,p,'Demo','Unidad ficticia',kind,driver,eid,p))
                    for j,kind in enumerate(FLOTA): doc('documentos_vehiculos','vehiculo_patente',p,kind,f'flota-{site}-{i}-{j}',-3 if i==qty and j==1 else 120)
                    op('mantenciones',dict(patente=p,fecha=str(today),tipo='Preventiva',estado='Programada',kilometraje='12000'),dict(patente=p,fecha=str(today)))
        print(f'DEMO32 OK: {count} nuevos PDFs; registros existentes conservados',flush=True)
