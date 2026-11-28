# MineRH 360 Enterprise 2.0 — prototipo de pruebas

Proyecto completo acumulativo. No incluye archivos personales ni SQLite original. No usar datos reales.

## Render independiente
Crear repositorio nuevo y subir el contenido de esta carpeta (backend y frontend al mismo nivel). Crear Web Service Python nuevo. Root Directory: backend. Build: pip install -r requirements.txt. Start: sh start.sh. Health check: /api/health. El mismo servidor sirve frontend y API; abrir /login.html. No necesita Vercel para esta prueba.

Variables: DATABASE_URL (Neon nuevo), SECRET_KEY (32+ caracteres aleatorios), BOOTSTRAP_USER (usuario elegido), BOOTSTRAP_PASSWORD (12+ caracteres). El arranque crea una empresa demo y administrador si el usuario no existe. No restablece contraseña existente. Opcional: R2_ACCOUNT_ID, R2_ACCESS_KEY, R2_SECRET_KEY, R2_BUCKET_NAME (bucket privado nuevo). Sin R2 los archivos locales pueden perderse al redesplegar. No reutilizar credenciales de producción. Ejecutar indices.sql individualmente en Neon después del primer arranque.

## Pruebas manuales
1. Abrir /api/health y /login.html. Entrar con usuario bootstrap.
2. Crear trabajador y vehículo ficticios; subir PDF ficticio y verificar alertas, documentos faltantes, visor y descarga.
3. Abrir Centro operacional. Crear registros de cada módulo, paginar, exportar y revisar auditoría.
4. Comprobar que API sin token devuelve 401 y empresa ajena devuelve 403. Crear segunda empresa de prueba por SQL administrado y repetir pruebas de aislamiento antes de cualquier uso real.
5. Medir Chrome Performance y Network con datos ficticios; comparar con versión estable. No se ha medido capacidad.

## Límites
Los módulos nuevos son registros básicos persistentes, no motores completos de turnos, mantenimiento ni acreditación por faena. No hay correo automático, recuperación segura, superadministración completa, pooling, versionado documental ni pruebas de integración. Las rutas originales de registro/recuperación/superadmin no están implementadas. Las fotos privadas requieren adaptación adicional del frontend. Auditoría básica posterior a respuesta, no transaccional. No es una versión comercial segura. Validación de sintaxis Python/JS únicamente; faltan dependencias locales y PostgreSQL para pruebas reales.
