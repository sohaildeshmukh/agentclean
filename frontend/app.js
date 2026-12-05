const $ = s => document.querySelector(s);
let datasetId = null, original = null, cleaned = null, currentView = 'original', filename = '';
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function showError(message) { const el=$('#error'); el.textContent=message; el.hidden=false; }
function setBusy(busy) { $('#clean-btn').disabled=busy; $('#clean-btn').textContent=busy?'◌  Processing…':'✳  Run standardization'; $('#run-state').textContent=busy?'RUNNING':'READY'; }
function renderProfile(p) {
  const missing = p.missing_cells ?? p.column_profile.reduce((n,c)=>n+c.missing,0);
  const metrics=[['ROWS',p.rows.toLocaleString(),'records'],['COLUMNS',p.columns,'fields'],['QUALITY SCORE',`${p.quality_score ?? 0}%`,'documented heuristic'],['MISSING CELLS',missing.toLocaleString(),'across dataset'],['DUPLICATE ROWS',p.duplicate_rows.toLocaleString(),'exact matches']];
  $('#metrics').innerHTML=metrics.map(m=>`<div class="metric"><div class="metric-label">${m[0]}</div><div class="metric-value">${m[1]}</div><div class="metric-foot">${m[2]}</div></div>`).join('');
  $('#profile-table tbody').innerHTML=p.column_profile.map(c=>`<tr><td>${esc(c.name)}</td><td><span class="type-pill">${esc(c.dtype)}</span></td><td class="${c.missing?'missing-cell':''}">${c.missing} <small>(${c.missing_pct}%)</small></td><td>${c.unique}</td><td>${c.samples.map(esc).join(', ')||'—'}</td></tr>`).join('');
  const beforeColumns=original?.profile?.column_profile||[]; const afterColumns=cleaned?.profile?.column_profile||[];
  const max=Math.max(1,...beforeColumns.map(c=>c.missing_pct),...afterColumns.map(c=>c.missing_pct));
  $('#quality-chart').innerHTML=p.column_profile.map(c=>{const before=beforeColumns.find(x=>x.name===c.name);const after=afterColumns.find(x=>x.name===c.name);const beforePct=before?.missing_pct??c.missing_pct;const afterPct=after?.missing_pct;return `<span class="qbar" title="${esc(c.name)} missing: before ${beforePct}%, after ${afterPct===undefined?'not run':afterPct+'%'}"><span class="q-pair"><i class="bar-before" style="height:${Math.max(beforePct?8:3,beforePct/max*100)}%"></i>${afterPct===undefined?'':`<i class="bar-after" style="height:${Math.max(afterPct?8:3,afterPct/max*100)}%"></i>`}</span><small>${esc(c.name)}</small></span>`;}).join('');
  const summaries=p.numeric_summary||[]; const maxBin=Math.max(1,...summaries.flatMap(s=>s.histogram.map(b=>b.count)));
  $('#distributions').innerHTML=summaries.length?summaries.map(s=>`<div class="distribution-row"><div class="distribution-meta"><b>${esc(s.name)}</b><span>median ${Number(s.median).toPrecision(4)} · ${s.outliers} IQR outliers</span></div><div class="histogram" aria-label="Distribution histogram for ${esc(s.name)}">${s.histogram.map(b=>`<i title="${b.count} values" style="height:${Math.max(4,b.count/maxBin*100)}%"></i>`).join('')}</div></div>`).join(''):'<span class="preview-note">No numeric columns available for distribution charts.</span>';
}function renderPreview(rows) {
  const cols=rows.length?Object.keys(rows[0]):(original?.columns||[]);
  $('#preview-table').innerHTML=`<thead><tr>${cols.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.map((row,index)=>`<tr>${cols.map(c=>{const before=original?.preview?.[index]?.[c];const aligned=cleaned?.profile?.rows===original?.profile?.rows;const changed=currentView==='cleaned'&&aligned&&before!==undefined&&String(before??'')!==String(row[c]??'');return `<td class="${changed?'changed-cell':''}"${changed?' title="Changed by standardization"':''}>${esc(row[c]===null?'—':row[c])}</td>`}).join('')}</tr>`).join('')}</tbody>`;
  $('#preview-title').textContent=currentView==='original'?'Original data':'Cleaned data';
  $('#preview-note').textContent=`Showing up to ${rows.length} rows. ${cleaned?.profile?.rows===original?.profile?.rows?'Highlighted cells changed in the cleaned preview.':'Cell highlighting is unavailable when rows were added or removed.'}`;
}function drawTrace(items) { $('#trace').classList.remove('empty-trace'); $('#trace').innerHTML=items.map(t=>`<div class="trace-item"><span class="trace-icon">✓</span><div><b>${esc(t.agent)}</b><p>${esc(t.message)}</p></div><small>${esc(t.status)}</small></div>`).join(''); }
async function refreshStorage() {
  try { const r=await fetch('/api/health'); const d=await r.json(); const supabase=d.persistence==='supabase'; $('#storage-badge').innerHTML=`<i></i> ${supabase?'Supabase connected':'Saved locally'}`; $('#history-mode').textContent=supabase?'SUPABASE':'LOCAL'; }
  catch { $('#storage-badge').textContent='Backend unavailable'; }
}
async function refreshJobs() {
  try { const r=await fetch('/api/jobs'); const d=await r.json(); const jobs=d.jobs||[]; $('#job-history').innerHTML=jobs.length?jobs.map(j=>`<div class="job-row"><span><b>${esc(j.original_filename)}</b><small>${esc(j.created_at||'Local session')} · ${Number(j.row_count||0).toLocaleString()} rows × ${Number(j.column_count||0)} columns</small></span><span class="status-chip">${esc(j.status)}</span></div>`).join(''):'<span class="preview-note">No recent jobs yet.</span>'; }
  catch { $('#job-history').innerHTML='<span class="preview-note">Job history is unavailable.</span>'; }
}
async function loadFile(file) {
  $('#error').hidden=true;
  if(!file)return;
  const form=new FormData();form.append('file',file);
  try {
    const response=await fetch('/api/upload',{method:'POST',body:form}); const data=await response.json();
    if(!response.ok)throw new Error(data.detail||'Upload failed.');
    datasetId=data.dataset_id;filename=data.filename;original=data;cleaned=null;currentView='original';
    $('#dataset-name').textContent=data.filename;renderProfile(data.profile);renderPreview(data.preview);
    $('#dashboard').hidden=false;$('#upload-card').hidden=true;$('#after-tab').disabled=true;
    $('#export-csv').disabled=true;$('#export-xlsx').disabled=true;$('#export-ml').disabled=true;$('#trace').classList.add('empty-trace');$('#trace').innerHTML='<span>◌</span> Run standardization to see the agent trace.';$('#run-state').textContent='READY';
    $('#workspace').scrollIntoView({behavior:'smooth'});
  } catch(e){showError(e.message)}
}
$('#file-input').addEventListener('change',e=>loadFile(e.target.files[0]));
$('#sample-btn').addEventListener('click',async()=>{try{const r=await fetch('/sample_data.csv');if(!r.ok)throw new Error('Sample data is unavailable.');const blob=await r.blob();loadFile(new File([blob],'customer_orders_sample.csv',{type:'text/csv'}));}catch(e){showError(e.message)}});
$('#replace-btn').addEventListener('click',()=>{$('#file-input').value='';$('#file-input').click()});
const dz=$('#dropzone');['dragenter','dragover'].forEach(name=>dz.addEventListener(name,e=>{e.preventDefault();dz.classList.add('drag')}));['dragleave','drop'].forEach(name=>dz.addEventListener(name,e=>{e.preventDefault();dz.classList.remove('drag')}));dz.addEventListener('drop',e=>loadFile(e.dataTransfer.files[0]));
$('#clean-btn').addEventListener('click',async()=>{
  if(!datasetId)return;
  setBusy(true);cleaned=null;currentView='original';
  const traceItems=[];drawTrace(traceItems);
  try{
    const response=await fetch('/api/clean/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({dataset_id:datasetId,goal:$('#goal').value,target_date_format:$('#date-format').value,remove_duplicates:$('#duplicates').checked,trim_text:$('#trim').checked,normalize_dates:$('#dates').checked,convert_numeric:$('#numeric').checked,normalize_identifiers:true,normalize_categories:true,winsorize_outliers:$('#outliers').checked,missing_strategy:$('#missing').value})});
    if(!response.ok){const e=await response.json();throw new Error(e.detail||'Standardization failed.');}
    const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='',data=null;
    while(true){const {value,done}=await reader.read();buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});let split;
      while((split=buffer.indexOf('\n\n'))>=0){const block=buffer.slice(0,split);buffer=buffer.slice(split+2);const line=block.split('\n').find(x=>x.startsWith('data: '));if(!line)continue;const event=JSON.parse(line.slice(6));
        if(event.type==='trace'){traceItems.push(event.trace);drawTrace(traceItems);}
        else if(event.type==='result')data=event.result;
        else if(event.type==='error')throw new Error(event.message||'Standardization failed.');
      }
      if(done)break;
    }
    if(!data)throw new Error('The cleaning stream ended before returning a result.');
    cleaned=data;renderProfile(data.profile);drawTrace(data.trace);$('#after-tab').disabled=false;$('#export-csv').disabled=false;$('#export-xlsx').disabled=false;$('#export-ml').disabled=false;$('#run-state').textContent='COMPLETE';currentView='cleaned';document.querySelectorAll('.toggle button').forEach(b=>b.classList.toggle('selected',b.dataset.view===currentView));renderPreview(data.preview);refreshJobs();
  }catch(e){showError(e.message)}finally{setBusy(false);if(cleaned)$('#run-state').textContent='COMPLETE';}
});
document.querySelectorAll('.toggle button').forEach(b=>b.addEventListener('click',()=>{if(b.disabled)return;currentView=b.dataset.view;document.querySelectorAll('.toggle button').forEach(x=>x.classList.toggle('selected',x===b));renderPreview(currentView==='original'?original.preview:cleaned.preview);if(currentView==='original')renderProfile(original.profile);else renderProfile(cleaned.profile);}));
$('#export-csv').addEventListener('click',()=>location.href=`/api/export/${datasetId}?format=csv`);$('#export-xlsx').addEventListener('click',()=>location.href=`/api/export/${datasetId}?format=xlsx`);$('#export-ml').addEventListener('click',()=>location.href=`/api/export/${datasetId}?format=ml_csv`);

refreshStorage(); refreshJobs();

$('#benchmark-btn').addEventListener('click',async()=>{const button=$('#benchmark-btn');button.disabled=true;button.textContent='Running�';try{const response=await fetch('/api/benchmark',{method:'POST'});const data=await response.json();if(!response.ok)throw new Error(data.detail||'Benchmark failed');$('#benchmark-results').textContent=JSON.stringify(data,null,2);$('#benchmark-results').hidden=false;$('#benchmark-status').textContent=data.measurements.some(x=>x.method==='direct_llm'&&x.accuracy!==null)?'MEASURED':'LOCAL ONLY';}catch(e){showError(e.message)}finally{button.disabled=false;button.textContent='Run reproducible benchmark';}});
