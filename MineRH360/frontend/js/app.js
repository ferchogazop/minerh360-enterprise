const API_URL = '/api';
const empresaId = localStorage.getItem('empresaId');
let todosLosDocumentos = []; 
let carpetaActual = ''; 
let documentosFiltrados = []; 
let paginaActual = 1;
let totalDocumentos = 0;
let solicitudActual = 0;
let filtroTimer;
const itemsPorPagina = 8; 
let pdfDoc = null;
let nombreArchivoActual = '';

// Aplicar modo oscuro globalmente al cargar cualquier página
if (localStorage.getItem('modoOscuro') === 'true') {
    document.body.classList.add('dark-mode');
}

// --- SISTEMA DE NOTIFICACIONES (TOASTS) CON BARRA ---
function mostrarToast(mensaje, tipo = 'success') {
    const contenedor = document.getElementById('toast-container');
    const toast = document.createElement('div');
    let bgClass = tipo === 'success' ? 'bg-green-500' : 'bg-red-500';
    let icono = tipo === 'success' ? 'fa-check-circle' : 'fa-circle-xmark';
    
    toast.className = `${bgClass} text-white px-5 py-3 rounded-lg shadow-xl flex flex-col relative overflow-hidden animate-slide-in mb-2`;
    toast.innerHTML = `
        <div class="flex items-center z-10">
            <i class="fa-solid ${icono} mr-3 text-lg"></i> 
            <span class="font-medium text-sm">${mensaje}</span>
        </div>
        <div class="absolute bottom-0 left-0 h-1 bg-white bg-opacity-40 w-full" id="bar-${Date.now()}"></div>
    `;
    
    const barra = toast.querySelector('div:last-child');
    barra.style.animation = 'toastProgress 3s linear forwards';
    
    contenedor.appendChild(toast);
    
    setTimeout(() => { 
        toast.style.opacity = '0'; 
        toast.style.transform = 'translateX(100%)'; 
        setTimeout(() => toast.remove(), 300); 
    }, 3000);
}

// --- CONTADORES ANIMADOS ---
function animarContador(idElemento, valorFinal) {
    const elemento = document.getElementById(idElemento);
    if(!elemento) return;
    let valorActual = 0;
    const incremento = valorFinal / 20; 
    const intervalo = setInterval(() => {
        valorActual += incremento;
        if (valorActual >= valorFinal) {
            valorActual = valorFinal;
            clearInterval(intervalo);
        }
        elemento.innerText = Math.round(valorActual);
    }, 30);
}

function configurarInterfaz() {
    const empresaNombre = localStorage.getItem('empresaNombre');
    const nombreRealActivo = localStorage.getItem('nombreRealUsuario') || 'Usuario';
    const fotoUsuario = localStorage.getItem('fotoUsuario');
    
    if(empresaNombre) {
        const sidebar = document.getElementById('nombre-empresa-sidebar');
        if(sidebar) {
            let icono = empresaNombre.includes('Rivas') ? 'fa-snowflake' : 'fa-mountain';
            sidebar.innerHTML = `<i class="fa-solid ${icono} mr-2 text-teal"></i> ${empresaNombre}`;
        }
    }
    if (document.getElementById('nombre-usuario')) {
        document.getElementById('nombre-usuario').innerText = nombreRealActivo;
    }
    if (document.getElementById('menu-nombre')) {
        document.getElementById('menu-nombre').innerText = nombreRealActivo;
    }
    if(fotoUsuario && fotoUsuario !== 'null' && fotoUsuario !== 'undefined' && fotoUsuario !== '') {
        const img = document.getElementById('foto-usuario');
        const inicial = document.getElementById('inicial-usuario');
        if(img && inicial) {
            img.src = `${API_URL}/ver/${fotoUsuario}`;
            img.classList.remove('hidden');
            inicial.classList.add('hidden');
        }
    } else {
        const inicial = document.getElementById('inicial-usuario');
        if(inicial) inicial.innerText = nombreRealActivo.charAt(0).toUpperCase();
    }
}

function toggleUserMenu() {
    const menu = document.getElementById('user-menu');
    if(menu) menu.classList.toggle('hidden');
}
document.addEventListener('click', function(event) {
    const menu = document.getElementById('user-menu');
    if (menu && !menu.contains(event.target) && !event.target.closest('.user-profile-btn')) {
        menu.classList.add('hidden');
    }
});

// --- CARGA NO BLOQUEANTE (Sin spinner que tape la pantalla) ---
async function cargarDocumentos() {
    const seq = ++solicitudActual;
    const params = new URLSearchParams({empresa_id: empresaId, page: paginaActual, limit: itemsPorPagina, q: document.getElementById('buscador')?.value || '', estado: document.getElementById('filtro-estado')?.value || '', tipo: document.getElementById('filtro-tipo')?.value || ''});
    try {
        const respuesta = await fetch(`${API_URL}/documentos?${params}`);
        if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);
        const data = await respuesta.json();
        if (seq !== solicitudActual) return;
        totalDocumentos = data.total;
        documentosFiltrados = data.items;
        if (paginaActual > 1 && !data.items.length) { paginaActual = Math.max(1, Math.ceil(data.total/itemsPorPagina)); return cargarDocumentos(); }
        renderizarTabla();
        cargarEstadisticas();
    } catch (error) { if (seq === solicitudActual) mostrarToast('Error al cargar documentos', 'error'); }
}

async function cargarEstadisticas() {
    try {
        const respuesta = await fetch(`${API_URL}/estadisticas?empresa_id=${empresaId}`);
        const stats = await respuesta.json();
        animarContador('stat-total', stats.total);
        animarContador('stat-vigentes', stats.vigentes);
        animarContador('stat-por-vencer', stats.por_vencer);
        animarContador('stat-vencidos', stats.vencidos);
        animarContador('stat-pendientes', stats.pendientes);
    } catch (error) { console.error(error); }
}

async function cargarSelectTrabajadores() {
    try {
        const res = await fetch(`${API_URL}/trabajadores?empresa_id=${empresaId}`);
        const trabajadores = await res.json();
        const select = document.getElementById('select-trabajador');
        if (select) {
            select.innerHTML = '<option value="">Seleccione un trabajador...</option>';
            trabajadores.forEach(t => {
                const option = document.createElement('option');
                option.value = `${t.rut} - ${t.nombre}`;
                option.textContent = `${t.rut} - ${t.nombre} (${t.cargo})`;
                select.appendChild(option);
            });
        }
    } catch (error) { console.error(error); }
}

function getIconoArchivo(nombre) {
    const extension = nombre.split('.').pop().toLowerCase();
    if (extension === 'pdf') return '<i class="fa-solid fa-file-pdf text-red-500 text-lg mr-3"></i>';
    if (extension === 'doc' || extension === 'docx') return '<i class="fa-solid fa-file-word text-blue-600 text-lg mr-3"></i>';
    if (extension === 'xls' || extension === 'xlsx') return '<i class="fa-solid fa-file-excel text-green-600 text-lg mr-3"></i>';
    return '<i class="fa-solid fa-file text-gray-500 text-lg mr-3"></i>';
}

function renderizarTabla() {
    const tabla = document.getElementById('tabla-documentos');
    if(!tabla) return;
    tabla.innerHTML = ''; 
    
    if (documentosFiltrados.length === 0) {
        tabla.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-gray-500">No se encontraron documentos.</td></tr>`;
        document.getElementById('count-docs').innerText = "0";
        document.getElementById('contenedor-paginacion').innerHTML = '';
        return;
    }
    const inicio = (paginaActual - 1) * itemsPorPagina;
    const fin = inicio + itemsPorPagina;
    const docsPagina = documentosFiltrados;
    const rol = localStorage.getItem('rolUsuario');

    const fragmento = document.createDocumentFragment();
    docsPagina.forEach((doc, index) => {
        const fila = document.createElement('tr');
        fila.className = `transition-colors duration-200 hover:bg-gray-100`;

        
        const fechaVenc = doc.fecha_vencimiento ? doc.fecha_vencimiento.split('-').reverse().join('-') : '';
        let badge = '';
        if(doc.estado === 'Vigente') badge = '<span class="bg-green-100 text-green-700 px-2 py-1 rounded-full text-xs font-semibold"><i class="fa-solid fa-check-circle mr-1"></i>Vigente</span>';
        if(doc.estado === 'Por vencer') badge = '<span class="bg-yellow-100 text-yellow-700 px-2 py-1 rounded-full text-xs font-semibold"><i class="fa-solid fa-clock mr-1"></i>Por vencer</span>';
        if(doc.estado === 'Vencido') badge = '<span class="bg-red-100 text-red-700 px-2 py-1 rounded-full text-xs font-semibold"><i class="fa-solid fa-times-circle mr-1"></i>Vencido</span>';
        if(doc.estado === 'Pendiente') badge = '<span class="bg-gray-200 text-gray-700 px-2 py-1 rounded-full text-xs font-semibold"><i class="fa-solid fa-hourglass-half mr-1"></i>Pendiente</span>';
        
        const botonEliminar = rol === 'Admin' ? `<button data-tooltip="Eliminar" onclick="eliminarDocumento(${doc.id})" class="hover:text-red-500 transition transform hover:scale-125"><i class="fa-solid fa-trash-can"></i></button>` : '';
        const iconoArchivo = getIconoArchivo(doc.nombre);

        fila.innerHTML = `
            <td class="p-3 text-gray-500">${inicio + index + 1}</td>
            <td class="p-3 flex items-center font-medium text-gray-800">${iconoArchivo}${doc.nombre}</td>
            <td class="p-3 text-gray-600"><div class="text-xs text-gray-500">${doc.trabajador.split(' - ')[0]}</div><div class="font-medium text-gray-800">${doc.trabajador.split(' - ')[1] || doc.trabajador}</div></td>
            <td class="p-3"><span class="bg-blue-50 text-blue-600 px-2 py-1 rounded-md text-xs font-medium border border-blue-100">${doc.tipo}</span></td>
            <td class="p-3 text-gray-600">${fechaVenc}</td>
            <td class="p-3">${badge}</td>
            <td class="p-3 text-center text-gray-500 space-x-3">
                <button data-tooltip="Ver Documento" onclick="abrirModalPdf('${doc.nombre}')" class="hover:text-teal transition transform hover:scale-125"><i class="fa-regular fa-eye"></i></button>
                <button data-tooltip="Descargar" onclick="descargarDocumento('${doc.nombre}')" class="hover:text-teal transition transform hover:scale-125"><i class="fa-solid fa-download"></i></button>
                ${botonEliminar}
            </td>`;
        fragmento.appendChild(fila);
    });
    tabla.appendChild(fragmento);
    document.getElementById('count-docs').innerText = totalDocumentos;
    generarPaginacion();
}

function generarPaginacion() {
    const contenedor = document.getElementById('contenedor-paginacion');
    if(!contenedor) return;
    contenedor.innerHTML = '';
    const totalPaginas = Math.ceil(totalDocumentos / itemsPorPagina);
    if (totalPaginas <= 1) return; 
    const btnAnt = document.createElement('button');
    btnAnt.innerHTML = '<i class="fa-solid fa-angle-left"></i>';
    btnAnt.className = `px-2 py-1 border border-gray-300 rounded ${paginaActual === 1 ? 'opacity-50 cursor-not-allowed' : 'hover:bg-gray-50 transition'}`;
    if (paginaActual > 1) btnAnt.onclick = () => { paginaActual--; cargarDocumentos(); };
    contenedor.appendChild(btnAnt);
    for (let i = Math.max(1, paginaActual - 2); i <= Math.min(totalPaginas, paginaActual + 2); i++) {
        const btn = document.createElement('button');
        btn.innerText = i;
        btn.className = i === paginaActual ? 'px-3 py-1 bg-teal text-white rounded font-medium shadow' : 'px-3 py-1 border border-gray-300 rounded hover:bg-gray-50 transition';
        if (i !== paginaActual) btn.onclick = () => { paginaActual = i; cargarDocumentos(); };
        contenedor.appendChild(btn);
    }
    const btnSig = document.createElement('button');
    btnSig.innerHTML = '<i class="fa-solid fa-angle-right"></i>';
    btnSig.className = `px-2 py-1 border border-gray-300 rounded ${paginaActual === totalPaginas ? 'opacity-50 cursor-not-allowed' : 'hover:bg-gray-50 transition'}`;
    if (paginaActual < totalPaginas) btnSig.onclick = () => { paginaActual++; cargarDocumentos(); };
    contenedor.appendChild(btnSig);
}

function aplicarFiltros() {
    paginaActual = 1;
    clearTimeout(filtroTimer);
    ++solicitudActual;
    filtroTimer = setTimeout(cargarDocumentos, 250);
}

function filtrarPorCarpeta(tipo) {
    carpetaActual = tipo;
    const filtroTipo = document.getElementById('filtro-tipo');
    if(filtroTipo) filtroTipo.value = tipo;
    
    const carpetas = document.querySelectorAll('#lista-carpetas li');
    carpetas.forEach(c => { c.classList.remove('bg-blue-50', 'text-blue-800', 'font-medium'); c.classList.add('text-gray-600'); });
    const seleccionada = Array.from(carpetas).find(c => c.getAttribute('onclick').includes(`'${tipo}'`));
    if (seleccionada) { seleccionada.classList.remove('text-gray-600'); seleccionada.classList.add('bg-blue-50', 'text-blue-800', 'font-medium'); }
    aplicarFiltros();
}

function abrirModal() {
    const modal = document.getElementById('modalSubir');
    const contenido = document.getElementById('modalContenido');
    if (!modal || !contenido) return;
    modal.classList.remove('hidden');
    const buscadorModal = document.getElementById('buscar-trabajador-modal');
    const selectTrabajador = document.getElementById('select-trabajador');
    if(buscadorModal) buscadorModal.value = '';
    if(selectTrabajador) selectTrabajador.selectedIndex = 0;
    setTimeout(() => { contenido.classList.remove('scale-95', 'opacity-0'); contenido.classList.add('scale-100', 'opacity-100'); }, 10);
}

function cerrarModal() {
    const modal = document.getElementById('modalSubir');
    const contenido = document.getElementById('modalContenido');
    if (!modal || !contenido) return;
    contenido.classList.remove('scale-100', 'opacity-100'); contenido.classList.add('scale-95', 'opacity-0');
    setTimeout(() => { modal.classList.add('hidden'); document.getElementById('formSubir').reset(); }, 300);
}

async function abrirModalPdf(nombreArchivo) {
    const modal = document.getElementById('modalPdf');
    const contenido = document.getElementById('modalPdfContenido');
    const canvas = document.getElementById('canvas-pdf');
    const loader = document.getElementById('loader-pdf');
    const titulo = document.getElementById('titulo-pdf');
    if(!modal || !canvas || !loader) return;
    
    nombreArchivoActual = nombreArchivo;
    if(titulo) titulo.innerText = nombreArchivo;
    
    modal.classList.remove('hidden');
    setTimeout(() => { contenido.classList.remove('scale-95', 'opacity-0'); contenido.classList.add('scale-100', 'opacity-100'); }, 10);
    canvas.classList.add('hidden');
    loader.classList.remove('hidden');
    loader.classList.add('flex');

    try {
        // Si el archivo viene de R2 (empieza con http), PDF.js lo carga directo.
        // Si es local, usa la ruta /api/ver/
        const url = `${API_URL}/ver/${encodeURIComponent(nombreArchivo)}`;
        const loadingTask = pdfjsLib.getDocument({url, httpHeaders: authHeaders()});
        pdfDoc = await loadingTask.promise;
        const page = await pdfDoc.getPage(1);
        const viewport = page.getViewport({ scale: 1.5 });
        const context = canvas.getContext('2d');
        canvas.height = viewport.height;
        canvas.width = viewport.width;
        await page.render({ canvasContext: context, viewport: viewport }).promise;
        loader.classList.add('hidden');
        loader.classList.remove('flex');
        canvas.classList.remove('hidden');
    } catch (error) {
        console.error("Error al cargar PDF:", error);
        loader.innerHTML = '<p class="text-red-500 text-center">No se pudo previsualizar. Por favor, descárgalo.</p>';
    }
}

function cerrarModalPdf() {
    const modal = document.getElementById('modalPdf');
    const contenido = document.getElementById('modalPdfContenido');
    if(!modal || !contenido) return;
    contenido.classList.remove('scale-100', 'opacity-100'); 
    contenido.classList.add('scale-95', 'opacity-0');
    setTimeout(() => { modal.classList.add('hidden'); pdfDoc = null; }, 300);
}

function descargarDesdeVisor() { 
    downloadPrivate(`${API_URL}/descargar/${encodeURIComponent(nombreArchivoActual)}`); 
}
function descargarDocumento(nombre) { 
    downloadPrivate(`${API_URL}/descargar/${encodeURIComponent(nombre)}`); 
}

async function eliminarDocumento(id) {
    if (confirm("¿Eliminar este documento permanentemente?")) {
        try {
            const respuesta = await fetch(`${API_URL}/eliminar/${id}`, { method: 'DELETE' });
            if (respuesta.ok) { mostrarToast('Documento eliminado', 'success'); cargarDocumentos(); } 
            else { mostrarToast('Error al eliminar', 'error'); }
        } catch (error) { mostrarToast('Error de conexión', 'error'); }
    }
}

function cerrarSesion() { sessionStorage.removeItem('minerhToken'); localStorage.clear(); window.location.href = 'login.html'; }

// --- INICIALIZACIÓN ---
document.addEventListener('DOMContentLoaded', () => {
    configurarInterfaz();
    
    const rol = localStorage.getItem('rolUsuario');
    if (rol !== 'Admin') { 
        const btnCargar = document.getElementById('btn-cargar-doc'); 
        if (btnCargar) btnCargar.style.display = 'none'; 
    }

    const buscador = document.getElementById('buscador');
    const filtroEstado = document.getElementById('filtro-estado');
    const filtroTipo = document.getElementById('filtro-tipo');
    const buscadorModal = document.getElementById('buscar-trabajador-modal');

    if(buscador) buscador.addEventListener('input', aplicarFiltros);
    if(filtroEstado) filtroEstado.addEventListener('change', aplicarFiltros);
    if(filtroTipo) filtroTipo.addEventListener('change', function() { filtrarPorCarpeta(this.value); });
    
    if(buscadorModal) {
        buscadorModal.addEventListener('input', function() {
            const filtro = this.value.toLowerCase();
            const select = document.getElementById('select-trabajador');
            const opciones = select.options;
            for (let i = 1; i < opciones.length; i++) {
                const texto = opciones[i].text.toLowerCase();
                opciones[i].style.display = texto.includes(filtro) ? '' : 'none';
            }
        });
    }

    if(document.getElementById('tabla-documentos')) {
        cargarDocumentos();
        cargarSelectTrabajadores(); 
    }
});
document.getElementById('formSubir')?.addEventListener('submit', async e=>{
 e.preventDefault(); const form=e.target, data=new FormData(form), files=data.getAll('archivo'), btn=e.submitter;
 if(btn)btn.disabled=true; let count=0;
 try { for(const file of files){const fd=new FormData(form);fd.set('archivo',file);fd.set('empresa_id',empresaId);const res=await fetch(`${API_URL}/subir`,{method:'POST',body:fd});if(!res.ok){const err=await res.json().catch(()=>({}));throw Error(err.error||'Error de subida');}count++;} mostrarToast(`${count} documentos registrados`,'success');cerrarModal(); }
 catch(err){mostrarToast(`${count} registrados. ${err.message}`,'error');} finally{if(btn)btn.disabled=false;cargarDocumentos();cargarEstadisticas();}
});
