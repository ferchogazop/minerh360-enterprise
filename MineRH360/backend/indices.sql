CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_doc_empresa_id ON documentos (empresa_id, id DESC);
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_doc_empresa_estado ON documentos (empresa_id, estado);
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_doc_empresa_tipo ON documentos (empresa_id, tipo);
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_vehdoc_empresa_patente ON documentos_vehiculos (empresa_id, vehiculo_patente);
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_trab_empresa_rut ON trabajadores (empresa_id, rut);
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_veh_empresa_patente ON vehiculos (empresa_id, patente);
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_usuario_empresa ON usuarios (empresa_id);
