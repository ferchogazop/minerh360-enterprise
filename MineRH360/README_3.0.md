# MineRH 360 Enterprise 3.0 — candidata

Base: Enterprise 2.2 candidata. No sustituir la aplicación original. No incluye secretos.

## Instalación
Render: Root Directory `MineRH360`, Build `pip install -r backend/requirements.txt`, Start `cd backend && sh start.sh`, Health `/api/health`. Mantener DATABASE_URL, SECRET_KEY, BOOTSTRAP_USER, BOOTSTRAP_PASSWORD y credenciales R2 del entorno Enterprise. El arranque añade session_version a usuarios; no elimina tablas. Conservar respaldo Neon y rama Git. La raíz abre login; `/enterprise.html` centro operacional; `/full.html` herramientas integradas. El cierre de sesión revoca todas las sesiones del usuario. El cambio de contraseña también.

## Flujos nuevos
- Crear faena y requisitos con estado Activo, cargo exacto o Todos, y tipo documental exacto. Crear trabajador y subir PDF vigente. Evaluar en Herramientas integradas. No equivale a autorización de ingreso.
- Generar turnos por trabajador y faena, con fechas de trabajo y descanso. No duplica fechas generadas por el mismo flujo. No calcula remuneraciones.
- Crear inventario con código único por empresa (el flujo rechaza códigos duplicados); registrar entrega/devolución desde Herramientas integradas. Historial no editable desde CRUD. Ajustes manuales de inventario siguen permitidos; revisar conciliación.
- Alertas de vencimiento bajo demanda, PDF de conteos y exportación Excel existente. No envía correos.
- Matriz de riesgos como registro administrativo, no evaluación profesional ni certificación.

## Validación
Desde raíz: `python tests/check.py`, `python tests/test_validation.py`, `python tests/test_full3.py`. Requiere Node para sintaxis JS. Pruebas unitarias aisladas; no sustituyen integración. Probar en Neon/R2 experimental: login, aislamiento de empresa, carga/visor/descarga personal y vehículos, requisitos vigentes/vencidos, turnos repetidos, saldo insuficiente y devolución, PDF/Excel, cierre de sesión y contraseña. Verificar `/api/health` versión 3.0-candidate. No usar datos reales.

## Límites pendientes
No incluye 2FA, recuperación por correo, suscripciones, QR, aprobaciones/versionado documental, permisos granulares, notificaciones programadas, conciliación completa de inventario, ni pruebas de integración reales. Administración superadmin heredada no está completa. No se ha auditado integralmente la seguridad, ni comprobado rendimiento, normativa o recuperación de backups. El diseño nuevo se concentra en centro operacional y herramientas integradas. Los módulos heredados conservan su interfaz. No es una versión comercial final.
