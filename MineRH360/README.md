# MineRH 360 Enterprise 2.1 — experimental
Actualización acumulativa del ZIP original. No reemplazar producción. Antes de desplegar, confirmar que DATABASE_URL y R2 apuntan exclusivamente a recursos experimentales y crear respaldo de Neon.

## Render (estructura del ZIP)
Root Directory: MineRH360
Build Command: pip install -r backend/requirements.txt
Start Command: cd backend && sh start.sh
Health Check: /api/health
Mantener variables actuales del servicio experimental. No cambiar credenciales ni ejecutar database.py (SQLite histórico). Bootstrap conserva el usuario existente y añade una columna e índices Enterprise sin borrar registros. No necesita Vercel.

## Cambios
Centro operacional con navegación, indicadores reales, búsqueda, edición, eliminación, paginación, exportación por módulo. Nuevos registros de contratos, asistencia, vigencia de exámenes e inspecciones. Campos ampliados compatibles con registros antiguos. Escritura Enterprise limitada a Admin/SuperAdmin; auditoría transaccional de cambios Enterprise. Los módulos originales conservan sus rutas. Los índices originales de indices.sql siguen siendo opcionales y deben ejecutarse individualmente en Neon experimental.

## Datos ficticios (opcional)
Desde una terminal con dependencias instaladas y variables del entorno experimental, dentro de backend, configurar ALLOW_DEMO_SEED=yes, DEMO_EMPRESA_ID con el ID confirmado de Empresa Demo, DEMO_COUNT (1–1000), y ejecutar `flask --app app seed-demo`. No se ejecuta al desplegar. Crea hasta 1000 trabajadores, 150 vehículos y 5 faenas ficticias, sin documentos ni usuarios adicionales. No usar en producción. Los identificadores DEMO no son RUT ni patentes reales.

## Validación manual
1. Salud, login y dashboard original; comprobar que los datos anteriores siguen presentes.
2. Crear, editar, buscar, exportar y eliminar un registro ficticio en cada módulo. Verificar persistencia al recargar y auditoría.
3. Probar usuario Analista: lectura permitida, cambios Enterprise rechazados. API sin token debe devolver 401; empresa ajena 403. Probar dos empresas experimentales y verificar que no se mezclen datos.
4. Probar documentos originales y R2 privado; sin R2 el disco local puede perder archivos al redesplegar.
5. Medir tiempos con DevTools antes/después de generar datos; no ejecutar carga masiva contra producción.

## Límites y pruebas
Validación estática Python y JavaScript mediante `python tests/check.py` (requiere Node), y sintaxis shell. No se ha ejecutado PostgreSQL, Flask ni navegador en este entorno. No se ha comprobado el despliegue. Los nuevos módulos siguen siendo registros operacionales JSONB, no motores relacionales de planificación, asistencia, acreditación, salud ni mantenimiento. No hay calendario avanzado, versionado de archivos, reportes PDF, notificaciones, recuperación segura, superadministración completa, revocación de tokens, pooling ni pruebas de carga. Auditoría de rutas originales sigue siendo posterior a la respuesta. No se certifica seguridad comercial. No usar datos personales reales ni información médica. Los enlaces de registro/recuperación/superadmin originales pueden seguir sin backend; fotos privadas pendientes de verificación.

## Actualización acumulativa 2.2 (candidata de pruebas)
- Subida PDF personal y flota: validación de titular, fechas y cabecera PDF; respuesta de inserción comprobada por el frontend. Los archivos huérfanos no se borran automáticamente para evitar pérdidas ante fallos ambiguos de PostgreSQL.
- Recuperación autenticada de R2 por clave, con verificación de pertenencia a la empresa; referencias URL antiguas de objetos planos admitidas si corresponden a un registro de esa empresa. No se realizan peticiones HTTP a URLs arbitrarias. Límite 20 MB. No activar acceso público. Documentos nuevos solo PDF; fotos conservan formatos originales.
- Escrituras API reservadas a administradores. Acreditación básica excluye documentos vencidos. Nuevos registros de acreditaciones, incidentes, capacitaciones y acciones correctivas, e indicadores por estado y vencimiento. No constituyen un motor automático de acreditación por faena ni control de asistencia biométrico.
- Validación estática de Python, JavaScript externo e inline y shell ejecutada. No se ejecutó PostgreSQL ni Flask ni R2: faltan dependencias y credenciales de prueba. No certifica seguridad: quedan pendientes revisión integral XSS de pantallas históricas, revocación de sesiones, pruebas de aislamiento y carga, versionado documental, recuperación de cuentas, reglas relacionales y reportes PDF.
- Mantener los respaldos existentes. Probar en Enterprise, no en el original. No ejecutar database.py. No modificar Neon manualmente. No utilizar datos reales.
