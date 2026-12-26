const $=id=>document.getElementById(id),num=n=>n.toLocaleString('vi-VN')
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const metric=(label,n,color)=>'<div><small>'+(color?'<i class="dot" style="color:'+color+'"></i>':'')+label+'</small><strong>'+num(n)+'</strong></div>'
const detail=s=>s.includes('NoneType')?'Không thể duyệt dữ liệu null':s.includes('unexpected HTML')?'Nhận HTML thay vì JSON':s==='HTTP 404'?'Không tìm thấy sản phẩm':s==='HTTP 500'?'Lỗi máy chủ':s==='HTTP 403'?'Truy cập bị từ chối':esc(s)
let rows=[],timer,current,working=false
const versions=['v1','v2']
let previous
function fill(config){
 for(const v of versions)for(const key of ['rate','workers','limit'])$(v+key).value=config[v][key]??''
}
$('configure').onclick=()=>{
 previous=current.settings
 $('fields').innerHTML=current.jobs.map(j=>{
  const v=j.v,c=j.running
  return '<fieldset><legend>API '+v.toUpperCase()+'</legend><small>'+(c?'Đang chạy · '+c.rate+' lượt/s · '+c.workers+' worker · '+(c.limit?num(c.limit)+' ID':'Tất cả ID'):'Không có cấu hình đang chạy')+'</small>'+
  [['rate','Lượt gửi / giây','0.01','100','any'],['workers','Số worker','1','64','1'],['limit','Giới hạn ID','1','600000','1']].map(([k,title,min,max,step])=>
   '<label><span>'+title+'<small>--'+k+'</small></span><input id="'+v+k+'" type="number" min="'+min+'" max="'+max+'" step="'+step+'" '+(k==='limit'?'placeholder="Tất cả"':'required')+'></label>').join('')+
   '<code id="'+v+'args"></code></fieldset>'
 }).join('')
 fill(previous);preview();$('notice').textContent='';$('config').showModal()
}
function preview(){
 for(const v of versions){
  const n=$(v+'limit').value
  $(v+'args').textContent='--rate '+$(v+'rate').value+' --workers '+$(v+'workers').value+(n?' --limit '+n:'')
 }
}
$('fields').oninput=preview
$('cancel').onclick=()=>$('config').close()
$('defaults').onclick=()=>{fill({v1:{rate:1,workers:3},v2:{rate:2,workers:3}});preview()}
$('settingsForm').onsubmit=async e=>{
 e.preventDefault()
 if(!current||working){$('notice').textContent='Hãy cập nhật lại dữ liệu.';return}
 let settings={}
 for(const v of versions)settings[v]={rate:+$(v+'rate').value,workers:+$(v+'workers').value,limit:+$(v+'limit').value||null}
 $('save').disabled=true
 try{
  const r=await fetch('/settings',{method:'POST',headers:{'Content-Type':'application/json','X-Tiki-Token':current.token},body:JSON.stringify({settings,previous}),signal:AbortSignal.timeout(8000)})
  if(!r.ok){$('notice').textContent=r.status===409?'Cấu hình đã thay đổi. Đóng và mở lại cài đặt.':'Không lưu được, kiểm tra các giá trị và tải lại trang.';await update();return}
  current.settings=settings
  $('config').close();$('feedback').textContent='Đã lưu cho lần khởi chạy tiếp theo.'
  await update()
 }catch{$('notice').textContent='Chưa xác nhận được kết quả. Hãy tải lại trang.'}
 finally{$('save').disabled=false}
}
function buttons(){
 $('configure').disabled=working||!current||current.busy
 const lock=working||$('refresh').disabled||!current||current.busy
 $('pause').disabled=lock||!!current.paused
 $('resume').disabled=lock||!current.paused
}
async function operate(action){
 if(!current||working||$(action).disabled)return
 const pause=action==='pause'
 working=true;buttons();clearTimeout(timer)
 $('feedback').textContent=pause?'Đang dừng và lưu tiến độ…':'Đang yêu cầu chạy tiếp…'
 try{
  const r=await fetch('/'+action,{method:'POST',headers:{'X-Tiki-Token':current.token,'X-Tiki-State':current.revision},signal:AbortSignal.timeout(160000)})
  $('feedback').textContent=r.ok?(pause?'Đã dừng cả hai.':'Đã gửi lệnh chạy tiếp.'):r.status===409?'Trạng thái đã thay đổi. Hãy kiểm tra lại.':'Không thực hiện được lệnh. Hãy tải lại trang.'
 }catch{$('feedback').textContent='Chưa xác nhận được kết quả. Hãy kiểm tra trạng thái.'}
 finally{
  working=false;current=null;buttons();await update()
  setTimeout(()=>{if(!working)update()},2500)
 }
}
$('pause').onclick=()=>operate('pause')
$('resume').onclick=()=>operate('resume')
function logs(){
 $('logs').innerHTML=rows.filter(r=>!$('filter').value||r[1]===$('filter').value).map(([t,v,id,status,err,retry])=>
 '<tr><td>'+esc(t.slice(11,19))+'<br><small>'+esc(t.slice(5,10).split('-').reverse().join('/'))+'</small></td><td>'+esc(v.toUpperCase())+'</td><td>'+esc(id)+'</td><td><b>'+(status?'HTTP '+esc(status):'Kết nối')+'</b> · '+detail(err)+(retry?' · Thử lại '+esc(retry):'')+'</td></tr>').join('')||'<tr><td colspan="4">Chưa có bản ghi</td></tr>'
}
function message(s){
 let m=s.match(/(\d+)\/(\d+) processed/)
 if(m)return 'Phiên này đã xử lý '+num(+m[1])+' / '+num(+m[2])+' ID'
 m=s.match(/(\d+) pending/)
 if(m)return 'Đang đồng bộ tiến độ phiên…'
 m=s.match(/retry (\d+\/\d+) in (\d+)s/)
 if(m)return detail(s.split(', retry')[0].replace(/^https?:\S+ /,''))+' · Lần '+m[1]+' · Chờ '+m[2]+' giây'
 return esc(s||'Chưa có cập nhật trong phiên')
}
let liveData={},liveBusy=false
function showProgress(j){
 const v=j.v,data=liveData[v],file=liveData.files?.[v]
 const p=data&&!data.stopped&&j.active&&String(data.pid)===String(j.pid)?data.progress:null
 const n=p?.products??j.ok,size=p?.size??1000
 const session=p?'Phiên này đã xử lý <b>'+num(p.completed)+' / '+num(p.todo)+' ID</b>':j.active?message(j.message):'Không có tiến trình đang chạy'
 const index=Math.floor(n/size)+1,filled=n%size
 const name='products-'+String(index).padStart(4,'0')+'.json'
 const final=j.state==='Hoàn tất'&&file&&file.files===Math.ceil(n/size)&&(!filled||file.items===filled)
 const last=file?.last?'Gần nhất · '+esc(file.last)+' · '+num(file.items)+' sản phẩm · '+file.time:''
 const summary=file?num(file.files)+' file đã ghi':'Không đọc được ổ lưu file'
 const retry=p&&j.message.includes('retry ')?'<small>'+message(j.message)+'</small>':''
 const bar=final?'':('<div class="row"><span>'+name+'</span><b>'+num(filled)+' / '+num(size)+'</b></div>'+
  '<div class="track"><i style="width:'+100*filled/size+'%"></i></div><small>Còn '+num(size-filled)+' sản phẩm để đủ file · '+summary+'</small>')
 $('storage-'+v).innerHTML='<div class="note">'+session+(j.speed!=null?' · '+num(j.speed)+' ID/giây':'')+retry+'</div>'+
  '<div class="box">'+(final?'<b>Đã xuất xong · '+summary+'</b>':bar)+'<small>'+last+'</small></div>'
}
function livePanel(v){
 return '<div class="journal"><div class="row"><h3>Hoạt động từng ID</h3><select id="show-'+v+'" aria-label="Lọc ID '+v+'"><option value="all">Tất cả</option><option value="pending">Đang cào</option><option value="ok">Thành công</option><option value="err">Lỗi</option></select></div><div class="liveList" tabindex="0" aria-label="Hoạt động ID '+v+'" id="list-'+v+'"></div><small class="liveStatus" id="live-'+v+'"></small></div>'
}
function showLive(v){
 const box=$('list-'+v),data=liveData[v],scope=$('show-'+v).value
 const rows=[]
 if(data)for(const r of [...data.pending,...data.finished]){
  const kind=r.ms==null?'pending':r.error?'err':'ok'
  if(scope!=='all'&&scope!==kind)continue
  const time=new Date(r.ts*1000).toLocaleTimeString('vi-VN',{hour12:false,timeZone:'Asia/Ho_Chi_Minh'})
  const result=kind==='pending'?'Đang cào':kind==='ok'?'Thành công':'Lỗi'
  const explanation=r.error?detail(r.error):''
  const status=r.status?'HTTP '+esc(r.status):kind==='err'?'Kết nối':''
  rows.push('<tr class="live'+kind+'"><td>'+time+'<small>'+(r.ms==null?'…':num(r.ms)+' ms')+'</small></td><td>'+esc(r.id)+(r.attempt?'<small>Thử lại '+r.attempt+'</small>':'')+'</td><td>'+result+(status?' · '+status:'')+(explanation&&explanation!==status?'<small>'+explanation+'</small>':'')+'</td></tr>')
 }
 const html=rows.length?'<table><thead><tr><th>Thời gian</th><th>ID sản phẩm</th><th>Kết quả</th></tr></thead><tbody>'+rows.join('')+'</tbody></table>':'<p>'+(data?'Chưa có lượt phù hợp.':'Chưa có dữ liệu từng ID.')+'</p>'
 if(box.dataset.prev!==html){
  const read=box.scrollTop>0,bottom=box.scrollHeight-box.scrollTop
  box.innerHTML=html;box.dataset.prev=html
  if(read)box.scrollTop=box.scrollHeight-bottom
 }
 $('live-'+v).textContent=data?(data.stopped?'Phiên đã dừng':data.pending.length+' đang cào')+' · '+data.finished.length+' lượt gần nhất · Cập nhật mỗi giây':'Đang chờ bộ cào'
}
async function pollLive(){
 if(document.hidden||liveBusy||!$('list-v1'))return
 liveBusy=true
 try{
  const res=await fetch('/live',{signal:AbortSignal.timeout(4000)})
  if(!res.ok)throw Error()
  liveData=await res.json();versions.forEach(showLive);current?.jobs.forEach(showProgress)
 }catch{for(const v of versions)$('live-'+v).textContent='Mất kết nối · Dữ liệu có thể đã cũ'}
 finally{liveBusy=false}
}
setInterval(pollLive,1000)
document.addEventListener('visibilitychange',pollLive)
function journalPanel(v){
 return '<div class="journal"><div class="row"><h3>Nhật ký '+v.toUpperCase()+'</h3><select aria-label="Lọc nhật ký '+v+'" id="scope-'+v+'"><option value="all">Gần nhất</option><option value="session">Phiên đang chạy</option><option value="progressed">Tiến độ và xuất file</option><option value="warning">Thử lại và lỗi</option></select></div><div class="console" tabindex="0" role="region" aria-label="Nhật ký '+v+'" id="log-'+v+'"></div><small id="summary-'+v+'"></small></div>'
}
function renderJournal(j){
 const list=$('log-'+j.v),scope=$('scope-'+j.v).value
 const entries=[]
 for(const [time,text,active] of j.history||[]){
  const kind=/retry \d+\//i.test(text)?'retry':/error|failed|timeout|403|429|exception|skipping|exhausted|thất bại/i.test(text)?'error':/processed,|published |pending$|products in /i.test(text)?'progressed':''
  if(scope==='session'&&!active||scope==='progressed'&&kind!=='progressed'||scope==='warning'&&!['retry','error'].includes(kind))continue
  entries.push('<div class="entry '+kind+'"><time>'+esc(time)+'</time><span>'+esc(text)+'</span></div>')
 }
 const empty=j.history==null?'Không đọc được nhật ký systemd.':scope==='session'&&!j.active?'Không có phiên đang chạy.':'Chưa có dòng nhật ký phù hợp.'
 const html=entries.join('')||'<p>'+empty+'</p>'
 if(list.dataset.last!==html){
  const bottom=list.scrollHeight-list.scrollTop,reading=list.scrollTop>0
  list.innerHTML=html;list.dataset.last=html
  if(reading)list.scrollTop=list.scrollHeight-bottom
 }
 $('summary-'+j.v).textContent=entries.length+' dòng · Mới nhất ở trên'+(scope==='all'?' · Gồm cả phiên trước':'')
}
function render(d){
 if(current&&current.revision!==d.revision) $("feedback").textContent=""
 current=d;buttons()
 let sum=k=>d.jobs.reduce((n,j)=>n+j[k],0),ok=sum('ok'),final=sum('final'),done=ok+final
 $('dashboard').hidden=false
 $('stamp').textContent='Cập nhật lúc '+d.time.slice(11)+' · '+d.time.slice(0,10).split('-').reverse().join('/')
 $('watch').textContent=d.timer==='active'?'Giám sát đang bật':'Giám sát đã tắt'
 $('watch').className='pill '+(d.timer==='active'?'':'bad')
 $('banner').textContent=[d.paused?'Tạm dừng · '+d.paused:'',d.missing.length?'Không đọc được nhật ký '+d.missing.join(', '):''].filter(Boolean).join(' · ')
 $('banner').hidden=!$('banner').textContent
 $('count').textContent=(100*done/d.total).toLocaleString('vi-VN',{minimumFractionDigits:2,maximumFractionDigits:2})+'%'
 let colors=['#155ed0','#0b9c80','#ed8263','#c7d3e4']
 $('bar').innerHTML=[ok,final].map((n,i)=>'<i style="background:'+colors[i+1]+';width:'+n*100/d.total+'%"></i>').join('')
 $('totals').innerHTML=metric('Đã xử lý / '+num(d.total),done,colors[0])+metric('Thành công',ok,colors[1])+metric('Đã chốt lỗi',final,colors[2])+metric('Còn lại',d.total-done,colors[3])
 let groups=new Map()
 if(!$('jobs').children.length){
  $('jobs').innerHTML=versions.map(v=>'<section><div id="metrics-'+v+'"></div><div class="storage" id="storage-'+v+'"></div>'+livePanel(v)+journalPanel(v)+'</section>').join('')

 }
 pollLive()
 for(const j of d.jobs){
  $('show-'+j.v).onchange=()=>{ $('list-'+j.v).scrollTop=0;showLive(j.v) }
  for(let [k,n] of j.types){if(!groups.has(k))groups.set(k,[0,0]);groups.get(k)[j.v==='v1'?0:1]=n}
  $('metrics-'+j.v).innerHTML='<div class="row"><div class="tools"><span class="api '+j.v+'">'+j.v.toUpperCase()+'</span><div><h2>API '+j.v.toUpperCase()+'</h2><small>'+(j.active?'PID '+esc(j.pid)+' · ':'')+(j.active?(j.rate??'—'):'Đã lưu '+d.settings[j.v].rate)+' lượt/giây</small></div></div><span class="pill '+(!j.active?'off':j.state==='Đang chạy'?'':'warn')+'">'+esc(j.state)+'</span></div><div class="metrics jobstats">'+metric('Thành công',j.ok)+metric('ID lỗi',j.errors)+metric('Cần thử lại',j.errors-j.final)+'</div>'
  showProgress(j)
  $('scope-'+j.v).onchange=()=>{ $('log-'+j.v).scrollTop=0;renderJournal(j) }
  renderJournal(j)
 }
 $('types').innerHTML=[...groups].sort((a,b)=>b[1][0]+b[1][1]-a[1][0]-a[1][1]).map(([k,[a,b]])=>'<div class="kind"><div class="row"><span>'+esc(k)+'</span><b>'+num(a+b)+'</b></div><div class="line"><i style="width:max(3px,'+100*(a+b)/sum('errors')+'%)"></i></div><small>V1 · '+num(a)+'　 V2 · '+num(b)+'</small></div>').join('')||'Chưa có lỗi'
 $('explain').textContent=num(sum('errors'))+' ID lỗi, trong đó '+num(sum('errors')-final)+' ID còn có thể thử lại.'
 rows=d.rows;logs()
}
function schedule(){clearTimeout(timer);if(!working&&+$('interval').value)timer=setTimeout(update,+$('interval').value*1000)}
async function update(){
 if(working||$('refresh').disabled)return
 $('refresh').disabled=true;buttons()
 try{let r=await fetch('/api',{signal:AbortSignal.timeout(12000)});if(!r.ok)throw Error();render(await r.json());$('failure').hidden=true}
 catch{current=null;buttons();$('failure').hidden=false}
 finally{$('refresh').disabled=false;buttons();schedule()}
}
$('filter').onchange=logs;$('refresh').onclick=update;$('interval').onchange=schedule;update()
