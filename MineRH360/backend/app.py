from flask import g, Flask, jsonify, request, send_from_directory, send_file
from flask_cors import CORS
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from itsdangerous import URLSafeTimedSerializer, BadSignature
import uuid
import random
import string
import pandas as pd
import io
import mimetypes
from urllib.parse import urlsplit, unquote
from botocore.exceptions import ClientError
import boto3
from botocore.client import Config

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
CORS(app, resources={r"/api/*": {"origins": os.environ.get("FRONTEND_ORIGINS", "http://localhost:5500").split(",")}})

# --- CONFIGURACIÓN DE CLOUDFLARE R2 ---
R2_ACCOUNT_ID = os.environ.get("R2_ACCOUNT_ID")
R2_ACCESS_KEY = os.environ.get("R2_ACCESS_KEY")
R2_SECRET_KEY = os.environ.get("R2_SECRET_KEY")
R2_BUCKET_NAME = os.environ.get("R2_BUCKET_NAME")
R2_PUBLIC_URL = os.environ.get("R2_PUBLIC_URL")

# Inicializar cliente S3 solo si las variables existen
s3_client = None
if all((R2_ACCOUNT_ID, R2_ACCESS_KEY, R2_SECRET_KEY, R2_BUCKET_NAME)) :
    s3_client = boto3.client(
        's3',
        endpoint_url=f'https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com',
        aws_access_key_id=R2_ACCESS_KEY,
        aws_secret_access_key=R2_SECRET_KEY,
        region_name='auto',
        config=Config(signature_version='s3v4')
    )

DATABASE_URL = os.environ.get("DATABASE_URL")
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db_connection():
    if not DATABASE_URL:
        raise psycopg2.OperationalError("DATABASE_URL no configurada")
    conn = psycopg2.connect(DATABASE_URL, connect_timeout=10)
    conn.autocommit = True
    return conn

def init_db_tables():
    conn = get_db_connection()
    conn.autocommit = False
    try:
        with conn:
            cur = conn.cursor()
            
            cur.execute('CREATE TABLE IF NOT EXISTS empresas (id SERIAL PRIMARY KEY, nombre TEXT NOT NULL, estado TEXT DEFAULT \'Activa\')')
            cur.execute('CREATE TABLE IF NOT EXISTS documentos (id SERIAL PRIMARY KEY, empresa_id INTEGER NOT NULL, nombre TEXT NOT NULL, trabajador TEXT NOT NULL, tipo TEXT NOT NULL, fecha_emision TEXT NOT NULL, fecha_vencimiento TEXT NOT NULL, estado TEXT NOT NULL, responsable TEXT NOT NULL)')
            cur.execute('CREATE TABLE IF NOT EXISTS trabajadores (id SERIAL PRIMARY KEY, empresa_id INTEGER NOT NULL, rut TEXT NOT NULL, nombre TEXT NOT NULL, email TEXT, telefono TEXT, foto_url TEXT, cargo TEXT, area TEXT, categoria TEXT, tipo_contrato TEXT, fecha_nacimiento TEXT, tipo_jornada TEXT, fecha_ingreso TEXT, fecha_vencimiento_contrato TEXT, talla_ropa TEXT, talla_zapato TEXT)')
            cur.execute('CREATE TABLE IF NOT EXISTS vehiculos (id SERIAL PRIMARY KEY, empresa_id INTEGER NOT NULL, patente TEXT NOT NULL, marca TEXT, modelo TEXT, anio TEXT, tipo_vehiculo TEXT, conductor_asignado TEXT)')
            cur.execute('CREATE TABLE IF NOT EXISTS documentos_vehiculos (id SERIAL PRIMARY KEY, empresa_id INTEGER NOT NULL, vehiculo_patente TEXT NOT NULL, nombre TEXT NOT NULL, tipo TEXT NOT NULL, fecha_emision TEXT NOT NULL, fecha_vencimiento TEXT NOT NULL, estado TEXT NOT NULL)')
            cur.execute('CREATE TABLE IF NOT EXISTS usuarios (id SERIAL PRIMARY KEY, empresa_id INTEGER NOT NULL, username TEXT UNIQUE NOT NULL, nombre_real TEXT, password TEXT NOT NULL, rol TEXT DEFAULT \'Admin\', reset_token TEXT, token_expiracion TEXT)')
            
            cur.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS session_version INTEGER NOT NULL DEFAULT 0")
    finally:
        conn.close()


import threading
_db_ready = False
_db_lock = threading.Lock()

@app.before_request
def ensure_database():
    global _db_ready
    if not request.path.startswith('/api/') or request.path in ('/api/keep-alive', '/api/health') or request.method == 'OPTIONS':
        return None
    if not _db_ready:
        with _db_lock:
            if not _db_ready:
                try:
                    init_db_tables()
                    _db_ready = True
                except Exception:
                    app.logger.exception("Error inicializando PostgreSQL")
                    return jsonify({'error': 'Base de datos no disponible. Revisar logs de Render.'}), 503

def session_serializer():
    key = os.environ.get('SECRET_KEY')
    if not key or len(key) < 32: raise RuntimeError('SECRET_KEY debe tener al menos 32 caracteres')
    return URLSafeTimedSerializer(key, salt='minerh-session-v1')

@app.before_request
def authorize_api():
    if not request.path.startswith('/api/') or request.method == 'OPTIONS': return
    if request.path in ('/api/login', '/api/health', '/api/keep-alive'): return

    try:
        token = request.headers.get('Authorization', '')
        if not token.startswith('Bearer '): raise BadSignature('missing')
        payload = session_serializer().loads(token[7:], max_age=28800)
        uid = payload['uid']
    except (BadSignature, KeyError, RuntimeError): return jsonify({'error': 'Sesión inválida'}), 401
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT u.id, u.empresa_id, u.rol, u.session_version FROM usuarios u JOIN empresas e ON e.id=u.empresa_id WHERE u.id = %s AND e.estado = 'Activa'", (uid,))
            g.user = cur.fetchone()
    finally: conn.close()
    if not g.user or g.user['session_version'] != payload.get('sv',0): return jsonify({'error': 'Sesión inválida'}), 401
    body = request.get_json(silent=True) if request.is_json else request.form
    if body is None: body = {}
    if request.is_json and not isinstance(body, dict): return jsonify(error="Formato inválido"), 400
    for source in (request.args, body):
        if 'empresa_id' in source and str(source['empresa_id']) != str(g.user['empresa_id']):
            return jsonify({'error': 'Empresa no autorizada'}), 403
    if request.path.startswith('/api/superadmin/') and g.user['rol'] != 'SuperAdmin': return jsonify({'error': 'Sin permiso'}), 403
    if request.path not in ('/api/full/password','/api/full/logout') and (request.method in ('POST','PUT','PATCH','DELETE') or request.path.startswith('/api/usuarios')) and g.user['rol'] not in ('Admin', 'SuperAdmin'): return jsonify({'error': 'Sin permiso'}), 403
    if request.endpoint == 'crear_usuario' and body.get('rol', 'Analista') not in ('Admin', 'Analista'): return jsonify({'error': 'Rol inválido'}), 400

@app.route('/')
def root():
    return send_from_directory(os.path.join(os.path.dirname(__file__),'../frontend'),'login.html')

@app.route('/api/health')
def health():
    try:
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute('SELECT 1')
        finally:
            conn.close()
        return jsonify({'status': 'ok', 'database': 'connected', 'version': '3.1-demo'})
    except Exception:
        app.logger.exception("Error de conexión PostgreSQL")
        return jsonify({'status': 'error', 'database': 'unavailable'}), 503


# --- FUNCIÓN PARA SUBIR A R2 ---
def subir_a_r2(archivo, nombre_archivo):
    if not nombre_archivo.lower().endswith(('.pdf', '.jpg', '.jpeg', '.png')): return None
    nombre_archivo = uuid.uuid4().hex + '_' + nombre_archivo
    if s3_client:
        try:
            s3_client.upload_fileobj(archivo, R2_BUCKET_NAME, nombre_archivo, ExtraArgs={'ContentType': mimetypes.guess_type(nombre_archivo)[0] or 'application/octet-stream'})
            return nombre_archivo
        except Exception as e:
            print(f"Error subiendo a R2: {e}")
            return None
    else:
        # Fallback a guardado local si R2 no está configurado
        ruta = os.path.join(app.config['UPLOAD_FOLDER'], nombre_archivo)
        archivo.save(ruta)
        return nombre_archivo # Devuelve solo el nombre para que el frontend use /api/ver/nombre

# --- ACTUALIZACIÓN AUTOMÁTICA DE ESTADOS ---
def actualizar_estados_automaticos(empresa_id):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            for tabla in ('documentos', 'documentos_vehiculos'):
                cur.execute(f"""UPDATE {tabla} SET estado = CASE WHEN fecha_vencimiento < %s THEN 'Vencido' WHEN fecha_vencimiento <= %s THEN 'Por vencer' ELSE 'Vigente' END WHERE empresa_id = %s AND fecha_vencimiento ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$' AND estado IN ('Vigente','Por vencer','Vencido') AND estado IS DISTINCT FROM CASE WHEN fecha_vencimiento < %s THEN 'Vencido' WHEN fecha_vencimiento <= %s THEN 'Por vencer' ELSE 'Vigente' END""", (datetime.now().date().isoformat(), (datetime.now().date()+timedelta(days=30)).isoformat(), empresa_id, datetime.now().date().isoformat(), (datetime.now().date()+timedelta(days=30)).isoformat()))
    finally: conn.close()

# --- ESTADÍSTICAS ---
@app.route('/api/estadisticas', methods=['GET'])
def obtener_estadisticas():
    empresa_id = request.args.get('empresa_id')
    if not empresa_id: return jsonify({'error': 'Falta empresa_id'}), 400
    actualizar_estados_automaticos(empresa_id)
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""SELECT COUNT(*),
        COUNT(*) FILTER (WHERE estado = 'Vigente'),
        COUNT(*) FILTER (WHERE estado = 'Por vencer'),
        COUNT(*) FILTER (WHERE estado = 'Vencido'),
        COUNT(*) FILTER (WHERE estado = 'Pendiente')
        FROM documentos WHERE empresa_id = %s""", (empresa_id,))
    total, vigentes, por_vencer, vencidos, pendientes = cur.fetchone()
    cur.close(); conn.close()
    return jsonify({'total': total, 'vigentes': vigentes, 'por_vencer': por_vencer, 'vencidos': vencidos, 'pendientes': pendientes})

# --- DOCUMENTOS PERSONAL ---
@app.route('/api/documentos', methods=['GET'])
def obtener_documentos():
    empresa_id = request.args.get('empresa_id')
    actualizar_estados_automaticos(empresa_id)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    if request.args.get('page') is None:
        cur.execute('SELECT * FROM documentos WHERE empresa_id = %s ORDER BY id DESC', (empresa_id,))
        docs = cur.fetchall(); cur.close(); conn.close()
        return jsonify(docs)
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(100, max(1, request.args.get('limit', 25, type=int)))
    clauses = ['empresa_id = %s']; params = [empresa_id]
    for field in ('estado', 'tipo'):
        if request.args.get(field):
            clauses.append(field + ' = %s'); params.append(request.args[field])
    if request.args.get('q'):
        clauses.append('(nombre ILIKE %s OR trabajador ILIKE %s)')
        params.extend(['%' + request.args['q'] + '%'] * 2)
    where = ' AND '.join(clauses)
    cur.execute('SELECT COUNT(*) AS total FROM documentos WHERE ' + where, params)
    total = cur.fetchone()['total']
    cur.execute('SELECT * FROM documentos WHERE ' + where + ' ORDER BY id DESC LIMIT %s OFFSET %s', params + [limit, (page-1)*limit])
    docs = cur.fetchall(); cur.close(); conn.close()
    return jsonify({'items': docs, 'total': total, 'page': page, 'limit': limit})

def registrar_documento(vehiculo=False):
    eid = g.user['empresa_id']
    f = request.form
    titular = f.get('patente' if vehiculo else 'trabajador', '').strip()
    tipo = f.get('tipo','').strip()
    responsable = f.get('responsable','').strip()
    archivo = request.files.get('archivo')
    if not titular or not tipo or (not vehiculo and not responsable) or not archivo or not archivo.filename:
        return jsonify(error='Completa los campos obligatorios'),400
    try:
        emision = datetime.strptime(f.get('fecha_emision',''), '%Y-%m-%d').date()
        vence = datetime.strptime(f.get('fecha_vencimiento',''), '%Y-%m-%d').date()
        if vence < emision: raise ValueError()
    except ValueError: return jsonify(error='Fechas inválidas'),400
    filename = secure_filename(archivo.filename)
    if not filename.lower().endswith('.pdf') or archivo.stream.read(5) != b'%PDF-':
        return jsonify(error='Selecciona un PDF válido'),400
    archivo.stream.seek(0)
    dias = (vence-datetime.now().date()).days
    estado = 'Vencido' if dias<0 else 'Por vencer' if dias<=30 else 'Vigente'
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            tabla,campo = ('vehiculos','patente') if vehiculo else ('trabajadores','rut')
            clave = titular if vehiculo else titular.split(' - ',1)[0]
            cur.execute(f'SELECT 1 FROM {tabla} WHERE empresa_id=%s AND {campo}=%s',(eid,clave))
            if not cur.fetchone(): return jsonify(error='Titular no encontrado'),404
            key = subir_a_r2(archivo,filename)
            if not key: return jsonify(error='No se pudo guardar el archivo'),502
            if vehiculo:
                cur.execute('INSERT INTO documentos_vehiculos (empresa_id,vehiculo_patente,nombre,tipo,fecha_emision,fecha_vencimiento,estado) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id',(eid,titular,key,tipo,emision.isoformat(),vence.isoformat(),estado))
            else:
                cur.execute('INSERT INTO documentos (empresa_id,trabajador,nombre,tipo,fecha_emision,fecha_vencimiento,estado,responsable) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id',(eid,titular,key,tipo,emision.isoformat(),vence.isoformat(),estado,responsable))
            return jsonify(mensaje='Documento registrado',id=cur.fetchone()[0]),201
    except Exception:
        app.logger.exception('Error registrando documento; revisar posible archivo huérfano')
        return jsonify(error='No se pudo registrar el documento'),500
    finally: conn.close()

@app.route('/api/subir', methods=['POST'])
def subir_documento():
    return registrar_documento()

# --- TRABAJADORES ---
@app.route('/api/trabajadores', methods=['GET'])
def obtener_trabajadores():
    empresa_id = request.args.get('empresa_id')
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute('SELECT * FROM trabajadores WHERE empresa_id = %s', (empresa_id,))
    trabajadores = cur.fetchall()
    cur.close(); conn.close()
    return jsonify([dict(t) for t in trabajadores])

@app.route('/api/trabajadores', methods=['POST'])
def crear_trabajador():
    data = request.form
    empresa_id = data.get('empresa_id')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        foto_url = None
        if 'foto' in request.files:
            archivo_foto = request.files['foto']
            if archivo_foto.filename != '':
                filename = secure_filename(f"perfil_{data.get('rut', 'user')}_{archivo_foto.filename}")
                foto_url = subir_a_r2(archivo_foto, filename)

        cur.execute('''
            INSERT INTO trabajadores (empresa_id, rut, nombre, email, telefono, foto_url, cargo, area, categoria, tipo_contrato, fecha_nacimiento, tipo_jornada, fecha_ingreso, fecha_vencimiento_contrato, talla_ropa, talla_zapato)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ''', (empresa_id, data.get('rut'), data.get('nombre'), data.get('email'), data.get('telefono'), foto_url, data.get('cargo'), data.get('area'), data.get('categoria'), data.get('tipo_contrato'), data.get('fecha_nacimiento'), data.get('tipo_jornada'), data.get('fecha_ingreso'), data.get('fecha_vencimiento_contrato'), data.get('talla_ropa'), data.get('talla_zapato')))
        conn.commit()
        return jsonify({'mensaje': 'Trabajador creado'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 400
    finally:
        cur.close(); conn.close()

@app.route('/api/trabajadores/<int:id>', methods=['DELETE'])
def eliminar_trabajador(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('DELETE FROM trabajadores WHERE id = %s AND empresa_id = %s', (id, g.user['empresa_id']))
    cur.close(); conn.close()
    return jsonify({'mensaje': 'Trabajador eliminado'}), 200

# --- VEHICULOS ---
@app.route('/api/vehiculos', methods=['GET'])
def obtener_vehiculos():
    empresa_id = request.args.get('empresa_id')
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute('SELECT * FROM vehiculos WHERE empresa_id = %s', (empresa_id,))
    vehiculos = cur.fetchall()
    cur.close(); conn.close()
    return jsonify([dict(v) for v in vehiculos])

@app.route('/api/vehiculos', methods=['POST'])
def crear_vehiculo():
    data = request.json
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute('INSERT INTO vehiculos (empresa_id, patente, marca, modelo, anio, tipo_vehiculo, conductor_asignado) VALUES (%s, %s, %s, %s, %s, %s, %s)', 
                    (data['empresa_id'], data['patente'], data['marca'], data['modelo'], data['anio'], data.get('tipo_vehiculo'), data.get('conductor_asignado')))
        conn.commit()
        return jsonify({'mensaje': 'Vehículo creado'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 400
    finally:
        cur.close(); conn.close()

@app.route('/api/eliminar-vehiculo/<int:id>', methods=['DELETE'])
def eliminar_vehiculo(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('DELETE FROM vehiculos WHERE id = %s AND empresa_id = %s', (id, g.user['empresa_id']))
    cur.close(); conn.close()
    return jsonify({'mensaje': 'Vehículo eliminado'}), 200

@app.route('/api/documentos-vehiculos', methods=['GET'])
def obtener_docs_vehiculos():
    empresa_id = request.args.get('empresa_id')
    patente = request.args.get('patente')
    actualizar_estados_automaticos(empresa_id)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    if patente:
        cur.execute('SELECT * FROM documentos_vehiculos WHERE empresa_id = %s AND vehiculo_patente = %s', (empresa_id, patente))
    else:
        cur.execute('SELECT * FROM documentos_vehiculos WHERE empresa_id = %s', (empresa_id,))
    docs = cur.fetchall()
    cur.close(); conn.close()
    return jsonify([dict(doc) for doc in docs])

@app.route('/api/subir-vehiculo', methods=['POST'])
def subir_documento_vehiculo():
    return registrar_documento(True)

@app.route('/api/eliminar-doc-vehiculo/<int:id>', methods=['DELETE'])
def eliminar_doc_vehiculo(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('DELETE FROM documentos_vehiculos WHERE id = %s AND empresa_id = %s', (id, g.user['empresa_id']))
    cur.close(); conn.close()
    return jsonify({'mensaje': 'Documento eliminado'}), 200

# --- CARGAS MASIVAS Y PLANTILLAS ---
@app.route('/api/trabajadores/masivo', methods=['POST'])
def carga_masiva_trabajadores():
    empresa_id = request.form.get('empresa_id')
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename.endswith(('.xls', '.xlsx')): return jsonify({'error': 'Debe subir un Excel válido'}), 400
    try:
        df = pd.read_excel(archivo)
        conn = get_db_connection(); cur = conn.cursor()
        insertados = 0
        for index, row in df.iterrows():
            try:
                cur.execute('INSERT INTO trabajadores (empresa_id, rut, nombre, email, telefono, cargo, area, categoria, tipo_contrato, fecha_nacimiento, tipo_jornada, fecha_ingreso, talla_ropa, talla_zapato) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)', 
                (empresa_id, str(row['RUT']), row['Nombre'], row.get('Email'), row.get('Telefono'), row['Cargo'], row.get('Area'), row.get('Categoria'), row.get('Tipo Contrato'), str(row.get('Fecha Nacimiento', '')), row.get('Jornada'), str(row.get('Fecha Ingreso', '')), row.get('Talla Ropa'), row.get('Talla Zapato')))
                insertados += 1
            except: pass
        conn.commit(); cur.close(); conn.close()
        return jsonify({'mensaje': f'{insertados} trabajadores importados'}), 201
    except Exception as e: return jsonify({'error': f'Error: {str(e)}'}), 500

@app.route('/api/vehiculos/masivo', methods=['POST'])
def carga_masiva_vehiculos():
    empresa_id = request.form.get('empresa_id')
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename.endswith(('.xls', '.xlsx')): return jsonify({'error': 'Debe subir un Excel válido'}), 400
    try:
        df = pd.read_excel(archivo)
        conn = get_db_connection(); cur = conn.cursor()
        insertados = 0
        for index, row in df.iterrows():
            try:
                cur.execute('INSERT INTO vehiculos (empresa_id, patente, marca, modelo, anio, tipo_vehiculo, conductor_asignado) VALUES (%s, %s, %s, %s, %s, %s, %s)', 
                (empresa_id, row['Patente'], row.get('Marca'), row.get('Modelo'), str(row.get('Año', '')), row.get('Tipo Vehiculo'), row.get('Conductor Asignado')))
                insertados += 1
            except: pass
        conn.commit(); cur.close(); conn.close()
        return jsonify({'mensaje': f'{insertados} vehículos importados'}), 201
    except Exception as e: return jsonify({'error': f'Error: {str(e)}'}), 500

@app.route('/api/descargar-plantilla/<tipo>', methods=['GET'])
def descargar_plantilla(tipo):
    if tipo == 'trabajadores': cols = ['RUT', 'Nombre', 'Email', 'Telefono', 'Cargo', 'Area', 'Categoria', 'Tipo Contrato', 'Fecha Nacimiento', 'Jornada', 'Fecha Ingreso', 'Talla Ropa', 'Talla Zapato']
    elif tipo == 'vehiculos': cols = ['Patente', 'Marca', 'Modelo', 'Año', 'Tipo Vehiculo', 'Conductor Asignado']
    else: return jsonify({'error': 'Tipo no válido'}), 400
    df = pd.DataFrame(columns=cols)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer: df.to_excel(writer, index=False, sheet_name=tipo.capitalize())
    output.seek(0)
    return send_file(output, download_name=f'plantilla_{tipo}.xlsx', as_attachment=True)

# --- ALERTAS GLOBALES (Para la pestaña de Alertas) ---
@app.route('/api/alertas-globales', methods=['GET'])
def obtener_alertas_globales():
    empresa_id = request.args.get('empresa_id')
    actualizar_estados_automaticos(empresa_id)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    
    # 1. Alertas de vencimiento de personal
    cur.execute("SELECT 'personal' as origen, nombre as titulo, trabajador as detalle, tipo, fecha_vencimiento, estado FROM documentos WHERE empresa_id = %s AND estado IN ('Por vencer', 'Vencido')", (empresa_id,))
    alertas_personal = cur.fetchall()
    
    # 2. Alertas de vencimiento de vehículos
    cur.execute("SELECT 'vehiculo' as origen, vehiculo_patente as titulo, tipo as detalle, tipo, fecha_vencimiento, estado FROM documentos_vehiculos WHERE empresa_id = %s AND estado IN ('Por vencer', 'Vencido')", (empresa_id,))
    alertas_vehiculos = cur.fetchall()
    
    # 3. Alertas de documentación faltante (Personal)
    cur.execute('SELECT id, rut, nombre, cargo, categoria FROM trabajadores WHERE empresa_id = %s', (empresa_id,))
    trabajadores = cur.fetchall()
    cur.execute("SELECT split_part(trabajador, ' - ', 1) AS titular, tipo FROM documentos WHERE empresa_id = %s", (empresa_id,))
    tipos_personal = {}
    for d in cur.fetchall(): tipos_personal.setdefault(d['titular'], set()).add(d['tipo'])
    alertas_faltantes_personal = []
    for t in trabajadores:
        reqs = ['Contrato', 'Examen Ocupacional', 'Inducción']
        if t['categoria'] == 'Conductor': reqs.append('Licencia de Conducir')
        elif t['categoria'] in ['Supervisor', 'Capataz']: reqs.append('Liderazgo HSEC')
        
        docs_subidos = tipos_personal.get(t['rut'], set())
        faltantes = [doc for doc in reqs if doc not in docs_subidos]
        
        if faltantes:
            alertas_faltantes_personal.append({
                'origen': 'personal_faltante',
                'titulo': t['nombre'],
                'detalle': t['rut'],
                'tipo': ', '.join(faltantes),
                'fecha_vencimiento': 'N/A',
                'estado': 'Faltante'
            })
            
    # 4. Alertas de documentación faltante (Vehículos)
    cur.execute('SELECT id, patente, marca, modelo FROM vehiculos WHERE empresa_id = %s', (empresa_id,))
    vehiculos = cur.fetchall()
    cur.execute("SELECT vehiculo_patente, tipo FROM documentos_vehiculos WHERE empresa_id = %s", (empresa_id,))
    tipos_vehiculos = {}
    for d in cur.fetchall(): tipos_vehiculos.setdefault(d['vehiculo_patente'], set()).add(d['tipo'])
    alertas_faltantes_vehiculos = []
    reqs_vehiculos = ['Permiso de Circulación', 'Seguro Obligatorio', 'Revisión Técnica', 'Certificado de Gases', 'Certificado de Mantención']
    
    for v in vehiculos:
        docs_subidos = tipos_vehiculos.get(v['patente'], set())
        faltantes = [doc for doc in reqs_vehiculos if doc not in docs_subidos]
        
        if faltantes:
            alertas_faltantes_vehiculos.append({
                'origen': 'vehiculo_faltante',
                'titulo': v['patente'],
                'detalle': f"{v['marca']} {v['modelo']}",
                'tipo': ', '.join(faltantes),
                'fecha_vencimiento': 'N/A',
                'estado': 'Faltante'
            })
            
    cur.close(); conn.close()
    
    # Unir todas las alertas
    todas = [dict(a) for a in alertas_personal] + [dict(a) for a in alertas_vehiculos] + alertas_faltantes_personal + alertas_faltantes_vehiculos
    return jsonify(todas), 200


# Rutas de compatibilidad con el frontend de acreditación.
def requisitos_personal(categoria):
    reqs = ['Contrato', 'Examen Ocupacional', 'Inducción']
    if categoria == 'Conductor': reqs.append('Licencia de Conducir')
    elif categoria in ('Supervisor', 'Capataz'): reqs.append('Liderazgo HSEC')
    return reqs

REQUISITOS_VEHICULO = ['Permiso de Circulación', 'Seguro Obligatorio', 'Revisión Técnica', 'Certificado de Gases', 'Certificado de Mantención']

def consultar_acreditacion(empresa_id, identificador=None, vehiculo=False):
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            tabla, campo = ('vehiculos', 'patente') if vehiculo else ('trabajadores', 'rut')
            sql = f'SELECT * FROM {tabla} WHERE empresa_id = %s'
            params = [empresa_id]
            if identificador is not None:
                sql += f' AND {campo} = %s'
                params.append(identificador)
            cur.execute(sql, params)
            registros = cur.fetchall()
            if vehiculo:
                cur.execute("SELECT vehiculo_patente AS titular, tipo FROM documentos_vehiculos WHERE empresa_id = %s AND estado IN ('Vigente','Por vencer') AND fecha_vencimiento >= CURRENT_DATE::text", (empresa_id,))
            else:
                cur.execute("SELECT trabajador AS titular, tipo FROM documentos WHERE empresa_id = %s AND estado IN ('Vigente','Por vencer') AND fecha_vencimiento >= CURRENT_DATE::text", (empresa_id,))
            docs = cur.fetchall()
            tipos_por_titular = {}
            for d in docs:
                titular = d['titular'] or ''
                if not vehiculo: titular = titular.split(' - ', 1)[0]
                tipos_por_titular.setdefault(titular, set()).add(d['tipo'])
            resultado = []
            for r in registros:
                clave = r[campo]
                tipos = tipos_por_titular.get(clave, set())
                reqs = REQUISITOS_VEHICULO if vehiculo else requisitos_personal(r['categoria'])
                estado = [{'documento': d, 'cargado': d in tipos} for d in reqs]
                resultado.append({campo: clave, 'nombre': r.get('nombre'), 'categoria': r.get('categoria'), 'estado': estado, 'documentos_faltantes': [d['documento'] for d in estado if not d['cargado']]})
            return resultado
    finally:
        conn.close()

@app.route('/api/acreditacion/trabajador/<path:rut>')
@app.route('/api/acreditacion/vehiculo/<path:patente>')
def acreditacion_individual(rut=None, patente=None):
    empresa_id = request.args.get('empresa_id', type=int)
    if not empresa_id: return jsonify({'error': 'Falta empresa_id'}), 400
    datos = consultar_acreditacion(empresa_id, patente if patente is not None else rut, patente is not None)
    return jsonify(datos[0]) if datos else (jsonify({'error': 'Registro no encontrado'}), 404)

@app.route('/api/acreditacion/vehiculos-faltantes')
@app.route('/api/acreditacion/trabajadores-faltantes')
def acreditacion_faltantes():
    empresa_id = request.args.get('empresa_id', type=int)
    if not empresa_id: return jsonify({'error': 'Falta empresa_id'}), 400
    datos = consultar_acreditacion(empresa_id, vehiculo=request.path.endswith('/vehiculos-faltantes'))
    return jsonify([d for d in datos if d['documentos_faltantes']])

@app.route('/api/alertas')
@app.route('/api/alertas-vehiculos')
def alertas_compatibilidad():
    empresa_id = request.args.get('empresa_id', type=int)
    if not empresa_id: return jsonify({'error': 'Falta empresa_id'}), 400
    actualizar_estados_automaticos(empresa_id)
    tabla = 'documentos_vehiculos' if request.path.endswith('-vehiculos') else 'documentos'
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"SELECT * FROM {tabla} WHERE empresa_id = %s AND estado IN ('Por vencer', 'Vencido') ORDER BY fecha_vencimiento", (empresa_id,))
            return jsonify(cur.fetchall())
    finally:
        conn.close()

# --- USUARIOS Y LOGIN ---
@app.route('/api/usuarios', methods=['GET'])
def obtener_usuarios():
    empresa_id = request.args.get('empresa_id')
    conn = get_db_connection(); cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute('SELECT id, username, nombre_real, rol FROM usuarios WHERE empresa_id = %s', (empresa_id,))
    usuarios = cur.fetchall(); cur.close(); conn.close()
    return jsonify([dict(u) for u in usuarios])

@app.route('/api/usuarios', methods=['POST'])
def crear_usuario():
    data = request.json
    empresa_id = data.get('empresa_id')
    conn = get_db_connection(); cur = conn.cursor()
    try:
        if not isinstance(data.get('password'), str) or len(data['password']) < 12: return jsonify(error='Contraseña mínima: 12 caracteres'), 400
        hashed = generate_password_hash(data['password'])
        cur.execute('INSERT INTO usuarios (empresa_id, username, nombre_real, password, rol) VALUES (%s, %s, %s, %s, %s)', 
                    (empresa_id, data.get('username'), data.get('nombre_real'), hashed, data.get('rol', 'Analista')))
        conn.commit()
        return jsonify({'mensaje': 'Usuario creado'}), 201
    except Exception:
        return jsonify({'error': 'El nombre de usuario ya existe'}), 400
    finally:
        cur.close(); conn.close()

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    if not isinstance(data,dict): return jsonify(error='Formato inválido'),400
    if not isinstance(data.get('username'), str) or not isinstance(data.get('password'), str): return jsonify(error='Credenciales inválidas'),400
    conn = get_db_connection(); cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT u.*, e.nombre as empresa_nombre FROM usuarios u JOIN empresas e ON u.empresa_id = e.id WHERE u.username = %s AND e.estado = 'Activa'", (data.get('username'),))
    user = cur.fetchone(); cur.close(); conn.close()
    if user and check_password_hash(user['password'], data.get('password')):
        return jsonify({'token': session_serializer().dumps({'uid': user['id'], 'sv': user['session_version']}), 'usuario': user['username'], 'nombre_real': user['nombre_real'], 'rol': user['rol'], 'empresa_id': user['empresa_id'], 'empresa_nombre': user['empresa_nombre']}), 200
    return jsonify({'error': 'Credenciales incorrectas'}), 401

# --- VER/DESCARGAR (Soporta R2 y Local) ---
@app.route('/api/ver/<path:filename>')
@app.route('/api/descargar/<path:filename>')
def archivo_privado(filename):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM documentos WHERE empresa_id=%s AND nombre=%s UNION ALL SELECT 1 FROM documentos_vehiculos WHERE empresa_id=%s AND nombre=%s UNION ALL SELECT 1 FROM trabajadores WHERE empresa_id=%s AND foto_url=%s LIMIT 1", (g.user['empresa_id'],filename)*3)
            if not cur.fetchone(): return jsonify(error='Archivo no encontrado'),404
    finally: conn.close()
    key = filename
    if filename.startswith(('https://','http://')):
        u = urlsplit(filename)
        key = unquote(u.path.lstrip('/'))
        if R2_BUCKET_NAME and key.startswith(R2_BUCKET_NAME+'/'): key=key[len(R2_BUCKET_NAME)+1:]
    if not key or any(part in ('', '.', '..') for part in key.split('/')) or '\\' in key or any(ord(ch)<32 for ch in key): return jsonify(error='Referencia de archivo inválida'),400
    attachment = request.path.startswith('/api/descargar/')
    try:
        if s3_client:
            obj = s3_client.get_object(Bucket=R2_BUCKET_NAME, Key=key)
            with obj['Body'] as body:
                data = body.read(20*1024*1024+1)
            if len(data)>20*1024*1024: return jsonify(error='Archivo demasiado grande'),413
            if not data: return jsonify(error='Archivo vacío'),422
            response = send_file(io.BytesIO(data), download_name=key.rsplit("/",1)[-1], mimetype=mimetypes.guess_type(key)[0] or 'application/octet-stream', as_attachment=attachment)
        else:
            response = send_from_directory(app.config['UPLOAD_FOLDER'], key, as_attachment=attachment)
        response.headers['Cache-Control']='private, no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        return response
    except ClientError as e:
        app.logger.warning('R2 error: %s',e.response.get('Error',{}).get('Code'))
        return jsonify(error='Archivo no disponible en R2'),404 if e.response.get('Error',{}).get('Code') in ('NoSuchKey','404') else 502

@app.route('/api/eliminar/<int:id>', methods=['DELETE'])
def eliminar_documento(id):
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute('DELETE FROM documentos WHERE id = %s AND empresa_id = %s', (id, g.user['empresa_id']))
    cur.close(); conn.close()
    return jsonify({'mensaje': 'Eliminado'}), 200
@app.route('/api/keep-alive', methods=['GET'])
def keep_alive():
    # Esta ruta solo existe para que los servicios de monitoreo mantengan el servidor despierto
    return jsonify({'status': 'ok', 'hora': datetime.now().strftime('%H:%M:%S')}), 200

from enterprise import register
register(app, get_db_connection, init_db_tables)

if __name__ == '__main__':
    app.run(debug=False, port=5000)