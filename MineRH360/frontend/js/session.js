window.MINERH_API = '/api';
(() => {
 const original = window.fetch.bind(window);
 window.fetch = async (input, options = {}) => {
 const url = new URL(typeof input === 'string' ? input : input.url, location.href);
 if (url.origin !== location.origin || !url.pathname.startsWith('/api/')) return original(input, options);
 const headers = new Headers(options.headers || (input instanceof Request ? input.headers : undefined));
 const token = sessionStorage.getItem('minerhToken');
 if (token) headers.set('Authorization', 'Bearer ' + token);
 const res = await original(input, {...options, headers});
 if (res.status === 401 && url.pathname !== '/api/login') { sessionStorage.removeItem('minerhToken'); localStorage.clear(); location.href='login.html'; }
 return res;
 };
})();
window.authHeaders = () => ({Authorization:'Bearer '+sessionStorage.getItem('minerhToken')});
window.downloadPrivate = async url => { try { const r=await fetch(url); if(!r.ok) throw Error('No disponible'); const blob=await r.blob(); const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download=decodeURIComponent(url.split('/').pop()); a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),10000); } catch(e){alert(e.message);} };
document.addEventListener('click',e=>{const a=e.target.closest('a[href*="/api/descargar-plantilla/"]');if(a){e.preventDefault();downloadPrivate(a.href);}});
