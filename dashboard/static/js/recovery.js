'use strict'
const byId=id=>document.getElementById(id)
const names={sequential:'Sequential',threads:'Multithreading',processes:'Multiprocessing',distributed:'Distributed'}
const form=byId('settings')
let token,loaded=false,sending=false
function settings(){
  return {mode:byId('mode').value,v1:+byId('v1').value,v2:+byId('v2').value,size:+byId('size').value}
}
function showResults(snapshot,dist,live){
  const nodes=byId('nodes')
  nodes.replaceChildren()
  Object.entries(live||dist?.nodes||{}).forEach(([key,value],idx)=>{
    const el=document.createElement('div')
    const count=document.createElement('strong')
    count.textContent=value+' ID'
    el.append('Worker '+(idx+1)+' · '+key.slice(0,6),count)
    nodes.append(el)
  })
  const mismatch=dist&&snapshot&&snapshot.config.size!==dist.done
  byId('cluster').textContent=live?'Đang chạy cụm mô phỏng…':dist?
    dist.at.replace('T',' ')+' · '+dist.done+' ID · Khởi động '+dist.startup+' s · Xử lý '+dist.seconds+' s · Tổng '+(dist.startup+dist.seconds).toFixed(3)+' s'+
    (mismatch?' · Khác cỡ mẫu, chưa so sánh với bảng dưới.':''):'Chưa có kết quả Docker.'

  if(!snapshot){
    byId('caption').textContent='Chưa có benchmark hoàn tất.'
    return
  }
  const {config,at}=snapshot
  const results=dist&&!mismatch?[...snapshot.results,dist]:snapshot.results
  byId('caption').textContent=at+' · '+config.size+' ID · V1 × '+config.v1+' / V2 × '+config.v2+' · Độ dài thanh biểu thị thời gian, ngắn hơn là nhanh hơn.'
  const max=Math.max(...results.map(r=>r.seconds))
  byId('rows').replaceChildren()
  byId('bars').replaceChildren()
  for(const r of results){
    const tr=document.createElement('tr')
    for(const value of [names[r.mode],r.done,r.seconds.toFixed(3)+' s',r.speed,r.p95+' ms',r.cpu+' s',r.rss+' MiB',(results[0].seconds/r.seconds).toFixed(3)+'×']){
      const td=document.createElement('td')
      td.textContent=value
      tr.append(td)
    }
    byId('rows').append(tr)
    const bar=document.createElement('div')
    bar.className='bar'
    const fill=document.createElement('i')
    fill.style.width=(100*r.seconds/max)+'%'
    bar.append(names[r.mode],fill,r.seconds.toFixed(2)+' s')
    byId('bars').append(bar)
  }
}
let lastMeasurement
function showLatency(measurement){
  if(!measurement || measurement.at===lastMeasurement)return
  const grid=document.createElement('div')
  grid.className='latencyGrid'
  measurement.profiles.forEach(({extra_ms,rows,choice},i)=>{
    const card=document.createElement('article')
    const title=document.createElement('h3')
    title.textContent='Node '+(i+1)+' · +'+extra_ms+' ms'
    const pick=document.createElement('strong')
    pick.textContent='Gợi ý '+choice+' worker'
    const table=document.createElement('table')
    const head=table.createTHead().insertRow()
    for(const label of ['Worker','Giây','ID/s','P95 ms']){
      const th=document.createElement('th')
      th.textContent=label
      head.append(th)
    }
    const body=table.createTBody()
    for(const item of rows){
      const row=body.insertRow()
      if(item.workers===choice)row.className='suggested'
      for(const value of [item.workers,item.seconds.toFixed(2),item.speed.toFixed(3),item.p95.toFixed(0)]){
        row.insertCell().textContent=value
      }
    }
    card.append(title,pick,table)
    grid.append(card)
  })
  const stamp=document.createElement('p')
  stamp.textContent='Lần đo riêng · '+new Date(measurement.at).toLocaleString('vi-VN')+' · 100 mẫu cho mỗi cấu hình'
  byId('latencyData').replaceChildren(grid,stamp)
  lastMeasurement=measurement.at
}
async function refresh(){
  try{
    const resp=await fetch('/recovery-status',{cache:'no-store'})
    if(!resp.ok)throw Error()
    const s=await resp.json()
    token=s.token
    if(!loaded){
      for(const [k,v] of Object.entries(s.config))byId(k).value=v
      loaded=true
    }
    for(const input of form.elements)input.disabled=s.busy||!s.available
    byId('distributed').disabled=s.busy||!s.available
    byId('stop').disabled=!s.busy
    byId('pilot').disabled=s.busy||!s.available
    const info=s.state
    const live=byId('live')
    live.replaceChildren()
    if(!s.available)live.textContent='Chưa có tệp mẫu 100 ID.'
    else if(s.failed||info.action==='error')live.textContent='Tác vụ lỗi. Kiểm tra journal của dashboard.'
    else if(s.busy){
      live.textContent=info.total?(info.action==='pilot'?'Chạy thật':'Mô phỏng')+' · '+names[info.mode]+' · '+info.done+' / '+info.total:'Đang chuẩn bị…'
      if(info.total){
        const progress=document.createElement('progress')
        progress.max=info.total; progress.value=info.done
        live.append(progress)
      }
    }else if(info.action==='stopped')live.textContent='Đã dừng. Kết quả benchmark bên dưới là lần hoàn tất gần nhất.'
    showLatency(s.node_benchmark)
    showResults(s.benchmark,s.distributed,s.busy&&info.mode==='distributed'?info.nodes:null)
    const p=s.pilot
    byId('pilotInfo').textContent=p?
      p.done+' / '+p.total+' ID · Khôi phục '+p.saved+' · 404 '+p.missing+' · Cần kiểm tra '+p.review+(p.reason?' · '+p.reason:'')
      :'Chưa chạy API thật trong luồng phục hồi.'
  }catch{
    byId('feedback').textContent='Không đọc được trạng thái. Đang thử lại.'
  }
}
async function send(action){
  if(sending||!token)return
  if(action!=='stop'&&!form.reportValidity())return
  const config=settings()
  if(action==='pilot'&&!confirm('Gọi Tiki thật cho tối đa '+config.size+' ID bằng '+names[config.mode]+'?'))return
  sending=true
  try{
    const resp=await fetch('/recovery-action',{method:'POST',headers:{'Content-Type':'application/json','X-Tiki-Token':token},
      body:JSON.stringify({action,config,confirmed:action==='pilot'})})
    byId('feedback').textContent=resp.ok?({compare:'Đã nhận benchmark 4 chế độ.',distributed:'Đã nhận benchmark Docker.',save:'Đã lưu cấu hình.',benchmark:'Đã nhận yêu cầu benchmark.',pilot:'Đã nhận yêu cầu chạy mẫu.',stop:'Đã yêu cầu dừng.'})[action]:
      resp.status===409?'Đang có tác vụ hoặc luồng chính chưa tạm dừng.':'Không thể thực hiện. Kiểm tra cấu hình và tải lại trang.'
    await refresh()
  }catch{byId('feedback').textContent='Không kết nối được dashboard.'}
  finally{sending=false}
}
form.onsubmit=e=>{e.preventDefault();send('save')}
for(const id of ['compare','distributed','benchmark','pilot','stop'])byId(id).onclick=()=>send(id)
refresh()
setInterval(refresh,2000)
