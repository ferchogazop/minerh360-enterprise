'use strict';
if(!sessionStorage.getItem('minerhToken'))location.replace('login.html');
const $=id=>document.getElementById(id);
async function api(path,options){const r=await fetch('/api/full/'+path,options);const d=await r.json();if(!r.ok)throw Error(d.error||'Error de servidor');return d}
function option(select,value,label){const o=document.createElement('option');o.value=value;o.textContent=label;select.append(o)}
async function catalog(){try{const d=await api('catalogo');for(const s of document.querySelectorAll('select[name=rut]')){option(s,'','Seleccionar');for(const x of d.trabajadores)option(s,x.rut,x.nombre+' · '+x.rut)}for(const s of document.querySelectorAll('select[name=faena]')){option(s,'','Seleccionar');for(const x of d.faenas)option(s,x,x)}}catch(e){$('global-status').textContent=e.message}}
function bind(id,fn){$(id).onsubmit=async e=>{e.preventDefault();const b=e.submitter;b.disabled=true;try{await fn(Object.fromEntries(new FormData(e.target)))}catch(err){$(id+'-result').textContent=err.message}finally{b.disabled=false}}}
const post=data=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
bind('compliance',async d=>{const r=await api('acreditacion?'+new URLSearchParams(d));$('compliance-result').textContent=[r.trabajador,r.estado,r.porcentaje===null?'':r.porcentaje+'%',...r.requisitos.map(x=>(x.cumple?'✓ ':'Pendiente: ')+x.documento)].join('\n')});
bind('schedule',async d=>{const r=await api('turnos',post(d));$('schedule-result').textContent=`Creados: ${r.creados} · Omitidos por existir: ${r.omitidos}`});
bind('password',async d=>{await api('password',post(d));sessionStorage.removeItem('minerhToken');location.replace('login.html')});
$('alerts').onclick=async()=>{try{const r=await api('alertas');$('alerts-result').textContent=r.map(x=>`${x.titular} · ${x.tipo} · ${x.dias<0?'Vencido hace '+(-x.dias):'Vence en '+x.dias} días`).join('\n')||'Sin alertas'}catch(e){$('alerts-result').textContent=e.message}};
$('pdf').onclick=()=>downloadPrivate('/api/full/reporte.pdf');$('excel').onclick=async()=>{try{const r=await fetch('/api/enterprise/exportar');if(!r.ok)throw Error('No disponible');const u=URL.createObjectURL(await r.blob());const a=document.createElement('a');a.href=u;a.download='operaciones.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(u),10000)}catch(e){$('global-status').textContent=e.message}};catalog();$('alerts').click();

bind('stock',async d=>{const r=await api('stock',post(d));$('stock-result').textContent='Movimiento registrado. Saldo: '+r.saldo});
