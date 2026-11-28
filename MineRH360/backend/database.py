import sqlite3
from werkzeug.security import generate_password_hash

def init_db():
    conn = sqlite3.connect('hr_system.db')
    cursor = conn.cursor()
    
    # 1. Tabla de Empresas
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS empresas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            estado TEXT DEFAULT 'Activa'
        )
    ''')
    
    # 2. Tabla de Documentos
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS documentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa_id INTEGER NOT NULL,
            nombre TEXT NOT NULL,
            trabajador TEXT NOT NULL,
            tipo TEXT NOT NULL,
            fecha_emision TEXT NOT NULL,
            fecha_vencimiento TEXT NOT NULL,
            estado TEXT NOT NULL,
            responsable TEXT NOT NULL,
            FOREIGN KEY (empresa_id) REFERENCES empresas(id)
        )
    ''')
    
    # 3. Tabla de Trabajadores
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS trabajadores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa_id INTEGER NOT NULL,
            rut TEXT NOT NULL,
            nombre TEXT NOT NULL,
            username TEXT NOT NULL,
            email TEXT,
            foto_url TEXT,
            cargo TEXT,
            area TEXT,
            rol TEXT DEFAULT 'Empleado',
            FOREIGN KEY (empresa_id) REFERENCES empresas(id)
        )
    ''')

    # 4. Tabla de Usuarios (CON CAMPOS DE RECUPERACIÓN)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa_id INTEGER NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            rol TEXT DEFAULT 'Admin',
            reset_token TEXT,
            token_expiracion TEXT,
            FOREIGN KEY (empresa_id) REFERENCES empresas(id)
        )
    ''')

    # Insertar datos de prueba iniciales
    cursor.execute('SELECT COUNT(*) FROM empresas')
    if cursor.fetchone()[0] == 0:
        # 1. Empresas
        cursor.execute("INSERT INTO empresas (nombre, estado) VALUES ('Rivas Climatización', 'Activa')")
        cursor.execute("INSERT INTO empresas (nombre, estado) VALUES ('Minera del Norte', 'Activa')")
        cursor.execute("INSERT INTO empresas (nombre, estado) VALUES ('MineRH 360 (Sistema)', 'Activa')")
        
        # 2. Documentos
        cursor.executemany('INSERT INTO documentos (empresa_id, nombre, trabajador, tipo, fecha_emision, fecha_vencimiento, estado, responsable) VALUES (?, ?, ?, ?, ?, ?, ?, ?)', [
            (1, "Contrato de trabajo.pdf", "TR-001 Carlos Rojas", "Contrato", "01-01-2024", "31-12-2024", "Vigente", "RR.HH."),
            (2, "Contrato minero.pdf", "TR-100 Juan Perez", "Contrato", "01-02-2024", "01-02-2025", "Vigente", "RR.HH.")
        ])

        # 3. Admins de cada empresa
        hashed_admin = generate_password_hash('admin')
        cursor.execute('INSERT INTO usuarios (empresa_id, username, password, rol) VALUES (1, ?, ?, "Admin")', ('admin_rivas', hashed_admin))
        cursor.execute('INSERT INTO usuarios (empresa_id, username, password, rol) VALUES (2, ?, ?, "Admin")', ('admin_minera', hashed_admin))
        
        # 4. SuperAdmin
        hashed_super = generate_password_hash('superadmin')
        cursor.execute('INSERT INTO usuarios (empresa_id, username, password, rol) VALUES (3, ?, ?, "SuperAdmin")', ('superadmin', hashed_super))

    conn.commit()
    conn.close()

if __name__ == '__main__':
    init_db()
    print("Base de datos inicializada con soporte para recuperación de contraseña.")