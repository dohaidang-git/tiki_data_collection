
const vs=['v1','v2'],sum=f=>vs.reduce((s,v)=>s+f(data[v]),0),N=data.unique,S=sum(d=>d.counts.saved),times=vs.flatMap(v=>data[v].stamps.map(x=>x[0])),first=Math.min(...times),last=Math.max(...times),span=last-first
let en=false,mode=0,scope='all'
const t=(vi,eng)=>en?eng:vi,n=(x,k=0)=>x.toLocaleString(en?'en-US':'vi-VN',{minimumFractionDigits:k,maximumFractionDigits:k}),pct=(a,b)=>n(a/b*100,2)+'%',dur=s=>Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m',date=s=>new Date((s+25200)*1000).toISOString().slice(5,16).replace('T',' ').replace(/(\d+)-(\d+)/,'$2/$1'),table=rows=>'<table>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</table>',kpis=rows=>'<div class=kpis>'+rows.map(([a,b,c])=>'<div><small>'+a+'</small><strong>'+b+'</strong><span>'+c+'</span></div>').join('')+'</div>',card=(title,body)=>'<article><h3>'+title+'</h3>'+body+'</article>'
const sessions=Object.values(runs).flat().sort((a,b)=>a[0]-b[0]),from=sessions[0][0],to=Math.max(...sessions.map(x=>x[1])),end=Math.max(...vs.map(v=>data[v].points.at(-1)[0]+data[v].start)),start=Math.min(...vs.map(v=>data[v].start)),processed=sum(d=>d.points.at(-1)[1])
let active=0,prev=0
for(let [a,b] of sessions){active+=Math.max(0,b-Math.max(a,prev));prev=Math.max(prev,b)}
function render(){
document.documentElement.lang=en?'en':'vi'
document.querySelector('nav').innerHTML=(location.protocol==='file:'?'':'<a class="back" href="/">← '+t('Vận hành','Monitor')+'</a>')+'<b><i>◈</i> TIKI / 02</b><a href="#perf">'+t('Hiệu năng','Performance')+'</a><a href="#quality">'+t('Dữ liệu','Data')+'</a><a href="#collection-architecture">'+t('Kiến trúc','Architecture')+'</a><a href="#parallel">404</a><button id="lang">'+(en?'VI':'EN')+'</button><button id="pdf">↓ PDF</button>'
document.querySelector('main').innerHTML=`
<section id="overview"><small>01 / Tiki · 17–27 DEC 2026 · UTC+7</small><h1>${t('Hành trình 600.000 ID sản phẩm','Tracking 600,000 product IDs')}</h1>
<p>${t('Hai bộ cào đã xử lý hết danh sách đầu vào. Hơn 44% ID kết thúc với HTTP 404, nên số sản phẩm lưu được thấp hơn đáng kể so với số ID đã xử lý.','Both partitions finished the input list. Over 44% of IDs ended in HTTP 404, explaining most of the gap between coverage and saved products.')}</p>
${kpis([[t('Đã xử lý','Processed'),n(N),'100% · '+t('0 ID chờ','0 pending')],[t('Đã lưu','Saved'),n(S),'336 JSON · '+pct(S,N)],[t('Khoảng quan sát','Export span'),dur(span),'17/12 19:05 → 27/12 10:02'],[t('Tốc độ phiên cuối','Last run rate'),n(processed/(end-start),2)+' ID/s',n(processed)+' ID · '+dur(end-start)]])}
<div class=grid><article><div class=row><h3 id=title></h3><div class=actions><select aria-label="Metric" id="mode">${[t('Tích lũy','Cumulative'),t('Theo ngày','Daily'),t('ID/s phiên cuối','Final run ID/s')].map((x,i)=>'<option value="'+i+'" '+(i===mode?'selected':'')+'>'+x+'</option>').join('')}</select><select aria-label="API" id="scope">${['all','v1','v2'].map(v=>'<option '+(v===scope?'selected':'')+' value="'+v+'">'+(v==='all'?t('Cả hai','Both'):v.toUpperCase())+'</option>').join('')}</select></div></div>
<div class=legend><span class=a>● V1</span><span class=b>● V2</span><span id=unit></span></div><div class=plot><div id=chart tabindex=0 role=img></div><div id=tip hidden></div></div><p id=note></p></article>
${card(t('Kết quả cuối cùng','Final outcomes'),`<div class=ring style="background:conic-gradient(var(--a) ${100*S/N}%,#52657b 0)"><div>${pct(S,N)}<small>${t('Đã lưu','Saved')}</small></div></div>`+table([[t('Sản phẩm','Products'),n(S)],['HTTP 404',n(N-S-1)],['HTTP 500',1],[t('ID trùng giữa hai bộ','Cross-partition duplicates'),0]]))}</div>
<aside>${t('Thời gian toàn đợt chưa xác định chính xác. Khoảng quan sát dựa trên lần ghi gần nhất của file JSON đầu và cuối, có tính cả thời gian dừng. Bình quân trong khoảng này đạt khoảng ','Full campaign duration is unknown. The span uses the earliest and latest JSON modification times and includes interruptions. Approximate export rate over this window is ')}${n(S/span,3)} ${t('sản phẩm/giây.','products/s.')}</aside></section>
<section id=perf><small>02 / Performance</small><h2>${t('Từ phân tải đến tốc độ thực tế','Work distribution and throughput')}</h2>
<p>${t('Kế hoạch chuyển giao phân bổ 29.615 ID từ V2 sang V1. Bảng dùng phân vùng lưu kết quả. Chênh lệch tỷ lệ lưu còn phụ thuộc vào tập ID mỗi bên nhận.','The handoff assigns 29,615 V2 IDs to V1. Results are grouped by storage partition. Differences in yield also reflect the input mix.')}</p>
${kpis([[t('Có nhật ký','Log coverage'),dur(to-from),'23/12 02:53 → 27/12 10:02'],[t('Dịch vụ hoạt động','Service uptime'),dur(active),pct(active,to-from)],[t('Cả hai dừng','Both offline'),dur(to-from-active),t('Trong kỳ có log','Within log window')],[t('Phiên mỗi bộ','Runs per partition'),runs.v1.length,'systemd · V1 & V2']])}
<div class="grid half">${card(t('So sánh phân vùng','Partition comparison'),table([['','V1','V2'],...[['ID',d=>n(Object.values(d.counts).reduce((a,b)=>a+b))],[t('Sản phẩm','Products'),d=>n(d.counts.saved)],[t('Tỷ lệ lưu','Yield'),d=>pct(d.counts.saved,Object.values(d.counts).reduce((a,b)=>a+b))],['HTTP 404',d=>n(d.counts['HTTP 404'])],['HTTP 500',d=>d.counts['HTTP 500']||0],[t('ID phiên cuối','Last run IDs'),d=>n(d.points.at(-1)[1])],[t('ID/s phiên cuối','Final ID/s'),d=>n(d.points.at(-1)[1]/d.points.at(-1)[0],3)]].map(([k,f])=>[k,...vs.map(v=>f(data[v]))])]))}
${card(t('Lịch hoạt động','Service timeline'),'<p>23/12 · 02:53 → 27/12 · 10:02</p>'+vs.map(v=>v.toUpperCase()+'<div class="band '+v+'">'+runs[v].map(([a,b])=>'<i title="'+date(a)+' – '+date(b)+'" style="left:'+100*(a-from)/(to-from)+'%;width:'+100*(b-a)/(to-from)+'%"></i>').join('')+'</div>').join('')+'<p>'+t('Tính hợp các khoảng chạy, gồm thời gian chờ và thử lại. Hai dịch vụ chạy cùng lúc chỉ được tính một lần.','Uptime merges overlapping intervals and includes waiting and retries.')+'</p><h3>'+t('Phiên cuối','Final run')+'</h3><p>'+t('Từ mốc ghi hàng đợi đến khi công bố kết quả. Tốc độ gộp đo trên thời gian thực của cả hai dịch vụ.','From the queue log to the final output message. Combined throughput uses elapsed wall time across both services.')+'</p>')}</div>
<aside>${t('Số ID hoàn tất đo khối lượng công việc. Tỷ lệ lưu đo lượng dữ liệu có thể sử dụng. Theo dõi cả hai chỉ số để tránh đánh giá tốc độ chỉ dựa trên số file xuất.','Completed IDs measure workload. Yield measures usable output. Track both to avoid judging speed by exported file counts alone.')}</aside></section>
${details()}`
document.querySelector('#lang').onclick=()=>{en=!en;render()}
document.querySelector('#pdf').onclick=()=>window.print()
document.querySelector('#mode').onchange=e=>{mode=+e.target.value;plot()}
document.querySelector('#scope').onchange=e=>{scope=e.target.value;plot()}
estimate()
plot()}
function details(){
const bytes=sum(d=>d.size),mb=x=>n(x/1e6,2)+' MB'
return `<section id=quality><small>03 / Quality & reliability</small><h2>${t('Kiểm chứng dữ liệu đầu ra','Validating the output')}</h2>
<p>${t('Đã so sánh từng bản ghi JSON với nội dung và thứ tự lưu trong SQLite. Toàn bộ 334.956 sản phẩm khớp.','Each JSON record was compared with its SQLite payload and sequence. All 334,956 products matched.')}</p>
<div class="grid half">${card(t('Độ đầy đủ theo trường','Field coverage'),table([[t('Trường','Field'),t('Thiếu','Missing'),t('Đạt','Valid')],...Object.keys(data.v1.quality).map(k=>{let total=sum(d=>d.quality[k]);return [k,n(S-total),n(100*total/S,3)+'%']})])+'<p>'+t('Giá phải lớn hơn 0. Các trường còn lại cần có giá trị, ảnh cần ít nhất một URL.','Price must be positive. Other fields must be populated, including at least one image URL.')+'</p>')}
${card(t('Sự kiện trong log lỗi','Error log events'),table([['HTTP','V1','V2'],...['404','403','500','200','network'].map(k=>[k=='200'?t('200 · xử lý','200 · parsing'):k==='network'?t('Không mã HTTP','No HTTP code'):k,...vs.map(v=>n(data[v].events[k]||0))])])+'<p>'+t('Có 51 lượt 403. Một ID có thể xuất hiện nhiều lần. Log không bao phủ toàn đợt nên số lượt khác với kết quả cuối theo ID.','There were 51 logged 403 responses. IDs may recur. Partial event logs and final ID outcomes have different coverage.')+'</p>')}</div>
${kpis([['JSON',mb(bytes),n(bytes/S,0)+' B / '+t('sản phẩm','product')],['SQLite + WAL + SHM',mb(sum(d=>d.checkpoint)),'V1 + V2'],['HTTP logs',mb(sum(d=>d.log)),'JSONL'],[t('1 triệu sản phẩm','1M products'),n(bytes/S/1000,2)+' GB',t('Ước tính JSON','Projected JSON')]])}
<aside>${t('Ưu tiên rà soát ID có lỗi 500 và 34 bản ghi giá không dương hoặc thiếu trước khi phân tích giá. Giữ riêng nhóm 404 để tính tỷ lệ bao phủ danh mục.','Review the single HTTP 500 and 34 missing or nonpositive prices before price analysis. Keep 404s separate for catalog coverage.')}</aside></section>
<section id="collection-architecture">
<small>04 A / 600K · Runtime</small>
<h2>${t('Kiến trúc vận hành đợt 600K','How the 600K collection ran')}</h2>
<p>${t('Một máy Linux chạy hai tiến trình Python độc lập. Trong phiên cuối, mỗi tiến trình có một nhóm ba luồng và một bộ giới hạn chung cho API của mình.','One Linux host ran two independent Python processes. In the final session each process used a three-thread pool and one shared rate limiter for its API.')}</p>
<div class="topology">
<div class="origin">3 CSV · ${n(N)} ID <span>→</span> ${t('Phân vùng theo vị trí trong danh sách','Partition by input position')}</div>
<div class="lanes">${vs.map((v,i)=>`<article>
<small class="${i?'b':'a'}">↓ ${t(i?'Vị trí chẵn':'Vị trí lẻ',i?'Even positions':'Odd positions')} · ${v.toUpperCase()}</small>
<h3>tiki-extract@${v}.service</h3>
<div class="threads"><span>T1</span><span>T2</span><span>T3</span></div>
<p>ThreadPoolExecutor · 1 req/s / API</p>
<div class="store">↓ SQLite WAL · ${v}<br>↓ ${n(data[v].counts.saved)} ${t('sản phẩm','products')} · ${data[v].stamps.length} JSON</div></article>`).join('')}</div>
<div class="origin">V2 <span>→</span> V1　·　handoff.json　·　${n(data.handoff)} ID</div>
</div>
<div class="grid half">${card(t('Phân công và chạy tiếp','Ownership and resume'),'<p>'+t('V1 nhận thêm 29.615 ID của V2. Hai tiến trình đối chiếu checkpoint của nhau, bỏ qua ID đã chốt. Mỗi bên có một bộ ghi, xuất lô tối đa 1.000 sản phẩm.','V1 took over 29,615 V2 IDs. Each process checks both checkpoints and skips terminal IDs. One writer per partition exports up to 1,000 products per batch.')+'</p>')}
${card(t('Điều phối và giám sát','Control and monitoring'),'<p>'+t('Dashboard gọi tiki_control qua systemd. Timer kiểm tra dịch vụ. Khi gặp 403, cờ tạm dừng dùng chung chặn cả hai luồng và hệ thống gửi cảnh báo Discord.','The dashboard uses tiki_control and systemd. A timer checks services. A 403 sets a shared pause flag for both jobs and triggers a Discord alert.')+'</p>')}</div>
<aside>${t('Cấu hình trên mô tả phiên cuối. Docker và Redis dành riêng cho thử nghiệm Recovery 404, tách khỏi số liệu thu thập 600K.','Settings describe the final run. Docker and Redis belong to the separate Recovery 404 experiment and are excluded from the 600K results.')}</aside></section>
<section id=scale><small>04 B / Hexagonal architecture</small><h2>${t('Mở rộng hệ thống thu thập','Scaling the collection system')}</h2>
<p>${t('Hai phân vùng dùng chung quy tắc nghiệp vụ. Các cổng xác định dữ liệu cần trao đổi, còn adapter chịu trách nhiệm giao tiếp với từng hệ thống.','Both partitions share business rules. Ports define data exchange and adapters handle integration with external systems.')}</p>
<div class=flow><div><b>01 · Inbound</b>CLI / Dashboard<br>systemd → tiki_control<br>V1 + V2</div><em>→</em><div><b>02 · Application + Domain</b>collect.run · control.change<br>normalize · retry_delay<br>Checkpoint · Export · ProductSource</div><em>←</em><div><b>03 · Outbound</b>Tiki V1 / V2 · CSV<br>SQLite WAL · JSON<br>Discord · Live</div></div>
<div class="grid half">${card(t('Thêm sàn mới','Add a marketplace'),'<p>'+t('Viết adapter ProductSource để ánh xạ sản phẩm về định dạng chung. Chọn adapter tại bootstrap, tách checkpoint và thư mục xuất theo sàn để tránh trùng ID.','Implement ProductSource and map records into the shared format. Select it at bootstrap and isolate checkpoints and exports by marketplace to prevent ID collisions.')+'</p>')}${card(t('Tăng số tiến trình','Scale out workers'),'<p>'+t('Mỗi phân vùng có một bộ ghi SQLite. Khi thêm tiến trình, cần phân chia quyền sở hữu ID ổn định và kiểm thử chạy lại. Nếu chạy nhiều máy, cần cơ chế chia việc và khóa dùng chung.','Each partition has a single SQLite writer. Additional processes require deterministic ownership and replay tests. Multiple hosts need shared coordination and locking.')+'</p>')}</div>
<aside>${t('Quy tắc khôi phục · Ghi checkpoint trước khi công bố lô JSON. Khi chạy tiếp, bỏ qua ID đã chốt và khôi phục các lô đầy đủ còn thiếu.','Recovery · Commit the checkpoint before publishing a JSON batch. On resume, skip terminal IDs and rebuild missing full batches.')}</aside>
<footer>Project_2 / 2026 · CSV × 3 · SQLite × 2 · JSON × 336 · HTTP logs · systemd journal · UTC+7</footer></section>
<section id=parallel><small>05 / Simulation · HTTP 404</small><h2>${t('Dự toán chạy lại song song','Parallel retry estimate')}</h2>
<p>${t('Hai hàng đợi chạy đồng thời. ID có nguồn được kiểm tra qua API còn lại. 5.452 ID thiếu nguồn được giao cho V2 để cân bằng tải.','Two parallel queues. Known sources switch APIs. V2 takes the 5,452 IDs without source metadata to balance the queues.')}</p>
<article><div class=sim><label for=batch>${t('Quy mô','Batch size')}<select id=batch><option value="1000">1 000 ID</option><option value="10000">10 000 ID</option><option value="0">${t('Tất cả','All')} · ${n(sum(d=>d.counts['HTTP 404']))}</option></select></label>
<label for=rate>${t('Tốc độ mỗi API','Rate per API')}<select id=rate><option value=".5">0.5 req/s</option><option value="1" selected>1 req/s</option><option value="2">2 req/s</option></select></label>
<div><small>${t('Thời gian lý tưởng','Ideal elapsed time')}</small><output id=eta></output></div></div>
<p id=queues></p></article><div class="grid half">
${card(t('Nguồn trả 404','Original 404 source'),table([['API',t('Số ID','IDs'),t('Kiểm tra qua','Check via')],['V1',n(recovery.v1.v1+recovery.v2.v1),'V2'],['V2',n(recovery.v1.v2+recovery.v2.v2),'V1'],[t('Chưa rõ','Unknown'),n(recovery.v1.unknown+recovery.v2.unknown),'V2']]))}
${card(t('Đề xuất chạy thử','Pilot design'),'<p>'+t('Chạy thử 1.000 ID với hai tiến trình, mỗi API một tiến trình. Đo số sản phẩm khôi phục, tốc độ thực và tỷ lệ lỗi. So sánh với lượt chạy tuần tự trên dữ liệu mô phỏng cùng độ trễ.','Test 1,000 IDs with one process per API. Measure recovery, throughput and errors. Compare parallel and sequential runs with matched latency on fixtures.')+'</p><p>'+t('Ghi kết quả riêng. Dừng cả hai nếu gặp 403.','Use isolated storage. Stop both on HTTP 403.')+'</p>')}</div>
<aside style="margin-top:20px">${t('Chỉ mô phỏng, không gọi API. Dự toán lấy thời gian của hàng đợi lâu hơn, chưa tính độ trễ, lần thử lại hay thời gian tạm dừng.','Simulation only. No API calls. Estimates use the slower queue and exclude latency, retries and pauses.')}</aside></section>`}
let batchSize='1000',budget='1'
function estimate(){
 const batch=document.querySelector('#batch'),rate=document.querySelector('#rate')
 batch.value=batchSize
 rate.value=budget
 function update(){
   batchSize=batch.value; budget=rate.value
   const a=vs.reduce((acc,v)=>acc+recovery[v].v2,0)
   const b=vs.reduce((acc,v)=>acc+recovery[v].v1+recovery[v].unknown,0)
   const total=+batchSize||a+b
   const x=Math.round(total*a/(a+b)),y=total-x
   const sec=Math.ceil(Math.max(x,y)/Number(budget))
   document.querySelector('#eta').textContent=dur(sec)+' '+(sec%60)+'s'
   document.querySelector('#queues').textContent='V1 · '+n(x)+' ID   /   V2 · '+n(y)+' ID'
 }
 batch.onchange=rate.onchange=update;update()
}
function plot(){
const chart=document.querySelector('#chart'),tip=document.querySelector('#tip'),W=Math.max(310,chart.clientWidth),H=235,L=45,R=W-18,off=7*3600,day=86400,base=Math.floor((first+off)/day)*day-off
const M=mode===2?Math.ceil((end-start)/600):Math.ceil((last-base)/day),sel=scope==='all'?vs:[scope]
let series=sel.map(v=>{
const d=data[v],vals=Array(M).fill(0)
if(mode===2){
for(let i=1;i<d.points.length;i++){
const [a,x]=d.points[i-1],[b,y]=d.points[i],u=d.start-start+a,w=d.start-start+b
if(w<=u)continue
for(let j=Math.floor(u/600);j<Math.ceil(w/600);j++)vals[j]+=(y-x)*(Math.min(w,(j+1)*600)-Math.max(u,j*600))/(w-u)/Math.min(600,end-start-j*600)
}
}else{
for(const [ts,c] of d.stamps)vals[Math.floor((ts-base)/day)]+=c
if(!mode)for(let i=1;i<M;i++)vals[i]+=vals[i-1]
}
return {v,vals,color:v==='v1'?'#54e5be':'#84abff'}})
let max=Math.max(...series.flatMap(s=>s.vals)),step=mode===2?.25:max>100000?50000:max>30000?10000:5000
max=Math.ceil(max/step)*step
let dx=(R-L)/M,x=i=>L+(i+.5)*dx,y=v=>H-12-(H-30)*v/max,label=i=>mode===2?date(start+i*600).slice(6):date(base+i*day).slice(0,5)
let svg='<svg viewBox="0 0 '+W+' '+(H+20)+'">'
for(let v=0;v<=max;v+=step)svg+='<path stroke="#30414d" stroke-dasharray="3 4" d="M'+L+' '+y(v)+'H'+R+'"/><text x="'+(L-8)+'" y="'+(y(v)+4)+'" text-anchor="end">'+(v>=1000?v/1000+'k':v)+'</text>'
for(let i=0;i<M;i+=Math.ceil(46/dx))svg+='<text x="'+x(i)+'" y="'+(H+10)+'" text-anchor="middle">'+label(i)+'</text>'
series.forEach(({vals,color,v},j)=>{
let line=vals.map((a,i)=>x(i)+','+y(a)).join(' ')
if(mode===1)vals.forEach((a,i)=>{svg+='<rect fill="'+color+'" x="'+(x(i)-dx*.4+j*dx*.8/series.length)+'" y="'+y(a)+'" width="'+(dx*.75/series.length)+'" height="'+(y(0)-y(a))+'"/>'})
else svg+='<polygon fill="'+color+'" opacity=".09" points="'+x(0)+','+y(0)+' '+line+' '+x(M-1)+','+y(0)+'"/><polyline fill="none" stroke="'+color+'" stroke-width="2.7" '+(v==='v2'?'stroke-dasharray="7 3"':'')+' points="'+line+'"/>'+vals.map((a,i)=>'<circle cx="'+x(i)+'" cy="'+y(a)+'" r="'+(mode?2:3.5)+'" fill="'+color+'"/>').join('')
})
chart.innerHTML=svg+'<path id="cursor" stroke="#ccc" visibility="hidden"/></svg>'
let i=0
function show(k){i=Math.max(0,Math.min(k,M-1));tip.hidden=false;tip.style.left=Math.max(0,Math.min(x(i),W-175))+'px';tip.innerHTML=label(i)+'<br>'+series.map(s=>s.v.toUpperCase()+' · '+n(s.vals[i],mode===2?3:0)).join('<br>');const bar=chart.querySelector('#cursor');bar.setAttribute('visibility','visible');bar.setAttribute('d','M'+x(i)+' 15 V'+y(0))}
chart.onpointermove=e=>show(Math.floor((e.clientX-chart.getBoundingClientRect().left-L)/dx))
chart.onfocus=()=>show(0)
chart.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(i+(e.key==='ArrowRight'?1:-1))}}
chart.onblur=chart.onpointerleave=()=>{tip.hidden=true;chart.querySelector('#cursor').setAttribute('visibility','hidden')}
document.querySelector('#title').textContent=mode===2?t('Tốc độ xử lý','Processing rate'):t('Sản phẩm xuất ra','Products exported')
document.querySelector('#unit').textContent=mode===2?'27/12 · ID/s':t('Sản phẩm · tháng 12','Products · December')
document.querySelector('#note').textContent=mode===2?t('Ước tính mỗi 10 phút từ chênh lệch các mốc tiến độ. Khoảng cuối ngắn hơn 10 phút.','10-minute estimates interpolated from progress logs. The final window is shorter.'):t('Theo ngày sửa file JSON, không phải thời điểm gọi API. Ngày không ghi file vẫn có thể phát sinh yêu cầu.','Based on JSON modification dates. Days without file writes can include API activity.')
chart.setAttribute('aria-label',document.querySelector('#title').textContent+' '+series.map(s=>s.v+' '+s.vals.map(v=>n(v,mode?2:0)).join(', ')).join(' '))
}
function printing(){
 const prior=[mode,scope]
 scope="all";mode=2;plot()
 const perf=document.querySelector('#perf')
 const speed=document.createElement('section')
 speed.id='speed'
 speed.innerHTML='<small>02 B / Throughput</small><h2>'+t('Tốc độ phiên cuối · 27/12','Last run throughput · 27 Dec')+'</h2><article><div class=legend><span class=a>● V1</span><span class=b>● V2</span>ID/s</div>'+document.querySelector('#chart').innerHTML+'<p>'+document.querySelector('#note').innerText+'</p></article><p>'+t('Dùng mốc tiến độ của từng phân vùng để tính số ID hoàn tất trên mỗi giây, gồm cả kết quả lỗi. Các mốc được nội suy tuyến tính.','Rates include terminal errors and use linear interpolation between partition progress samples.')+'</p>'
 perf.after(speed)
 mode=0;plot()
 ;[mode,scope]=prior
}
render();window.onresize=plot;window.onbeforeprint=printing;window.onafterprint=()=>{document.querySelector('#speed')?.remove();plot()}
