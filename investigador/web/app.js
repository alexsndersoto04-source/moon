const $=s=>document.querySelector(s); let current=null, timer=null;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path,options){const r=await fetch(path,options);const d=await r.json();if(!r.ok)throw Error(d.error||'Error');return d}
async function history(){const list=await api('/api/investigations');$('#count').textContent=list.length;$('#history').innerHTML=list.map(x=>`<button class="${x.id===current?'active':''}" data-id="${x.id}">${esc(x.problem.slice(0,65))}<br><small>${esc(x.status)} · #${x.id}</small></button>`).join('');$('#history').querySelectorAll('button').forEach(b=>b.onclick=()=>open(+b.dataset.id))}
function compose(){current=null;clearTimeout(timer);$('#compose').hidden=false;$('#detail').hidden=true;history()}
function link(url,title){try{let u=new URL(url);if(u.protocol!=='https:')return esc(title);return `<a href="${esc(u.href)}" target="_blank" rel="noopener noreferrer">${esc(title)} ↗</a>`}catch{return esc(title)}}
function dataDetails(data){return `<details class="technical"><summary>Ver registro completo</summary><pre>${esc(JSON.stringify(data,null,2))}</pre></details>`}
function renderRecord(r){
 const names={representacion:'Representación del problema',analisis_temporal:'Análisis temporal',analisis_grupos:'Análisis por grupos',memoria:'Memoria relacionada',documentos:'Documentos',evidencia:'Evidencia recuperada',verificacion_citas:'Comprobación de citas',revision_afirmaciones:'Revisión de afirmaciones',busqueda:'Búsqueda',plan_busqueda:'Plan de búsqueda',transferencia:'Transferencia candidata',plan:'Plan experimental',estrategias:'Experiencia de estrategias',verificacion_externa:'Contraste externo',datos:'Datos y análisis descriptivo',hipotesis:'Hipótesis candidata',experimento:'Experimento · verificación reservada',fuentes:'Fuentes externas',sintesis:'Análisis del modelo',conclusion:'Conclusión',evento:'Registro'};
 const d=r.data; let body='';
 if(r.kind==='evidencia') body=`<p class="subtle">Fragmentos recuperados; requieren lectura y revisión de contexto.</p>${d.extractos.map(x=>`<div class="evidence"><div class="source">${x.url?link(x.url,x.titulo):esc(x.titulo)} <span>${esc(x.id)}</span></div><blockquote>${esc(x.texto)}</blockquote><small>${esc(x.procedencia)}</small></div>`).join('')}`;
 else if(r.kind==='revision_afirmaciones'){
  const v=d.resultado;body=`<div class="source">Revisión ${esc(d.iteracion)} <span>${esc(v.estado)}</span></div>${(v.afirmaciones||[]).map(x=>`<div class="evidence"><strong>${esc(x.afirmacion)}</strong><small>${esc(x.estado)}</small>${x.referencias.map(ref=>`<blockquote>“${esc(ref.cita)}” <small>${esc(ref.id)} · ${esc(ref.estado)}</small></blockquote>`).join('')}</div>`).join('')}${(v.alertas||[]).map(a=>`<p class="warning">Posible conflicto entre afirmaciones ${esc(a.afirmaciones.join(' y '))}: ${esc(a.motivos.join(', '))}. Necesita revisión.</p>`).join('')}<p class="subtle">${esc(v.limites||v.error||'')}</p>${dataDetails(d)}`;
 }else if(r.kind==='sintesis') body=`<p>${esc(d.texto)}</p><small>${esc(d.estado)}</small>`;
 else if(r.kind==='conclusion') body=`<div class="source">${esc(d.estado)}</div><p>${esc(d.texto)}</p>${dataDetails(d)}`;
 else if(r.kind==='experimento') body=`<div class="source">${esc(d.variables.join(' × '))} <span>${esc(d.estado)}</span></div><p>${esc(d.metodo)} · descubrimiento: ${esc(d.r_descubrimiento?.toFixed(3))} · verificación: ${d.r_verificacion==null?'sin datos':esc(d.r_verificacion.toFixed(3))}</p><small>${esc(d.limitaciones)}</small>${dataDetails(d)}`;
 else if(r.kind==='hipotesis') body=`<p>${esc(d.descripcion)}</p><small>${esc(d.prediccion||d.falsacion)}</small>${dataDetails(d)}`;
 else if(r.kind==='evento') body=`<p>${esc(d.mensaje)}</p>${d.error?`<small>${esc(d.error)}</small>`:''}${dataDetails(d)}`;
 else if(r.kind==='busqueda') body=`<p>${esc(d.consulta)} · ${esc(d.resultados)} resultados</p>${dataDetails(d)}`;
 else body=dataDetails(d);
 return `<article class="card"><h2>${esc(names[r.kind]||r.kind)}</h2>${body}</article>`;
}
async function open(id){
 current=id;clearTimeout(timer);$('#compose').hidden=true;$('#detail').hidden=false;
 try{
  const d=await api('/api/investigations/'+id);if(current!==id)return;
  $('#detail').innerHTML=`<div class="eyebrow">INVESTIGACIÓN #${d.id} · ${esc(d.domain||'GENERAL')}</div><div class="detailhead"><h1>${esc(d.problem)}</h1><span class="badge">${esc(d.status)} · ${esc(d.stage)}</span></div>${d.error?`<p>${esc(d.error)}</p>`:''}${['failed','interrupted','pending'].includes(d.status)?'<button id="resume" class="primary">Reanudar investigación</button>':''}${d.status==='completed'&&d.records.some(r=>r.kind==='experimento')?'<div class="card"><h2>Contrastar con datos externos</h2><p>Selecciona otro CSV con las mismas columnas. Comprueba que sea independiente del original.</p><input id="verify-file" type="file" accept=".csv,text/csv"><button id="verify" class="primary">Contrastar candidatos</button></div>':''}${d.records.map(renderRecord).join('')}`;
  if($('#verify'))$('#verify').onclick=async()=>{try{const f=$('#verify-file').files[0];if(!f)throw Error('Selecciona un CSV');if(f.size>2000000)throw Error('El CSV supera 2 MB');await api('/api/investigations/'+id+'/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({csv:await f.text()})});open(id)}catch(e){alert(e.message)}};
  if($('#resume'))$('#resume').onclick=async()=>{try{await api('/api/investigations/'+id+'/resume',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});open(id)}catch(e){alert(e.message)}};
  history();if(['pending','running'].includes(d.status))timer=setTimeout(()=>open(id),2000)
 }catch(e){$('#detail').textContent=e.message}
}
$('#new').onclick=compose;
$('#form').onsubmit=async e=>{e.preventDefault();const button=$('#form button');button.disabled=true;try{const file=$('#file').files[0];if(file&&file.size>2000000)throw Error('El CSV supera 2 MB');const docs=[...$('#docs').files];if(docs.length>5||docs.reduce((n,f)=>n+f.size,0)>1000000)throw Error('Máximo 5 documentos y 1 MB en total');if(docs.some(f=>!/\.(txt|md)$/i.test(f.name)))throw Error('Solo se admiten documentos TXT y Markdown');const documents=await Promise.all(docs.map(async f=>({title:f.name,text:await f.text()})));const d=await api('/api/investigations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({problem:$('#problem').value,domain:$('#domain').value,csv:file?await file.text():'',documents,time_column:$('#time-column').value,group_column:$('#group-column').value,search:$('#search').checked})});open(d.id)}catch(err){alert(err.message)}finally{button.disabled=false}};
history();
