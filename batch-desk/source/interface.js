const $=id=>document.getElementById(id);
let batch=null, epoch=0;
function text(id,value){$(id).textContent=String(value);}
function addRows(id,rows){
 const target=$(id);target.replaceChildren();
 for(const row of rows){
  const tr=document.createElement('tr');
  for(const [i,val] of row.entries()){
   const td=document.createElement('td');td.textContent=val;
   if(id==='queue'&&i===1)td.className='tags';
   tr.append(td);
  }
  target.append(tr);
 }
}
function updateQueue(){
 if(!batch)return;
 const selected=$('reason').value;
 const rows=batch.held.flatMap(r=>r.issues.filter(c=>!selected||c===selected).map(c=>[r.record,...ISSUE[c]]));
 $('queue-wrap').hidden=!rows.length;
 text('queue-note',rows.length?'Showing '+Math.min(80,rows.length)+' of '+rows.length+' issue entries. The review download includes all issues.':'No issues match this view.');
 addRows('queue',rows.slice(0,80));
}
function show(data,label){
 batch=checkCsv(data);
 $('file-error').hidden=true;$('result').hidden=false;$('clear').disabled=false;
 text('source',label);
 text('total',batch.total);text('accepted',batch.accepted.length);text('held',batch.held.length);
 text('balance',batch.total+' checked = '+batch.accepted.length+' ready + '+batch.held.length+' held');
 text('detail',batch.reasons+' issue '+(batch.reasons===1?'entry.':'entries.')+(batch.ignored?' '+batch.ignored+' blank records skipped.':'')+(batch.extraColumns?' '+batch.extraColumns+' extra columns excluded from exports.':''));
 text('status',batch.total+' records checked: '+batch.accepted.length+' ready, '+batch.held.length+' held.');
 const opts=[['','All issues'],...Object.keys(ISSUE).filter(c=>batch.held.some(r=>r.issues.includes(c))).map(c=>[c,({width:'Wrong number of fields',empty_name:'Missing business name',long_name:'Business name too long',id:'Invalid record ID',country:'Invalid country',duplicate:'Duplicate key',email:'Email format',formula:'Formula-like value'})[c]])];
 $('reason').replaceChildren(...opts.map(([value,label])=>{const o=document.createElement('option');o.value=value;o.textContent=label;return o;}));
 updateQueue();
 addRows('ok-preview',batch.accepted.slice(0,10).map(x=>x.row.slice(0,3)));
 $('accepted-download').disabled=!batch.accepted.length;
 $('held-download').disabled=!batch.held.length;
}
function error(message){batch=null;$('result').hidden=true;$('file-error').hidden=false;text('file-error',message);text('status','');$('clear').disabled=false;}
function download(name,value){
 const url=URL.createObjectURL(new Blob([value],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download=name;a.click();
 setTimeout(()=>URL.revokeObjectURL(url),3000);
}
$('sample').addEventListener('click',()=>{epoch++;$('csv-file').value='';show(SAMPLE,'Fictional training sample');});
$('clear').addEventListener('click',()=>{epoch++;batch=null;$('csv-file').value='';$('result').hidden=true;$('file-error').hidden=true;$('clear').disabled=true;text('status','Batch cleared.');$('sample').focus();});
$('csv-file').addEventListener('change',async e=>{
 const file=e.currentTarget.files[0];if(!file)return;const call=++epoch;
 try{
  if(file.size>1_000_000)throw new Error('Use a UTF-8 CSV under 1 MB.');
  const value=await file.text();if(call!==epoch)return;
  if(value.includes('\uFFFD'))throw new Error('The file may not be valid UTF-8. Save it as CSV UTF-8 and try again.');
  show(value,file.name);
 }catch(err){if(call===epoch)error(err.message);}
});
$('reason').addEventListener('change',updateQueue);
$('template').addEventListener('click',()=>download('batch-desk-template.csv',template()));
$('accepted-download').addEventListener('click',()=>{if(batch)download('batch-desk-accepted.csv',acceptedCsv(batch));});
$('held-download').addEventListener('click',()=>{if(batch)download('batch-desk-review.csv',heldCsv(batch));});
