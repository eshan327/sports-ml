const $ = s => document.querySelector(s);
const all = s => [...document.querySelectorAll(s)];
const names = ["Combined", "Moneyline", "Run line"];
const colors = ["#084dff", "#008577", "#ef810d"];
const scenarios = ["Base", "With costs", "Stress"];
const studies = [
 ["H16","Exchange vs sportsbooks","189 graded games","Kalshi’s small accuracy gain was uncertain.","Inconclusive","At one hour before first pitch, the Kalshi midpoint beat the mean of DraftKings and FanDuel by 0.000455 Brier points. The 95% interval for the difference ranged from −0.001518 to +0.000662. The midpoint is not a fill price."],
 ["H15","Weekend price movement","2,394 weekend games","The effect reversed on fresher quotes.","Inconclusive","Compared consensus at 90 and 5 minutes before weekend day games against 8,931 other games. The difference in squared forecast error was +0.000032. Its weekly interval crossed zero."],
 ["H14","Weather revisions","14 paired forecasts","Seven games kept the same total.","Inconclusive","Across three outdoor parks, two prices moved with the temperature revision, three moved against it and two held still. Archive timestamps are proxies for availability."],
 ["H13","First five innings","17 complete games","Coverage was too thin to price bullpen fatigue.","Inconclusive","Paired half-run prices implied the probability of a tie after five innings. Only 17 of 390 games had the necessary prices, including four ties."],
 ["H12","Pitcher strikeouts","163 verified grades","Recent start length increased forecast error.","Retired","On May and June holdouts, market log loss was 0.67715 versus 0.68379 with recent workload. Only 22 delayed selections had verified grades, losing 2.74 units."],
 ["H11","Run-line pricing","124 simulated bets","The joint model lost 8.55 units.","Retired","Moneyline and total information failed to improve consistently on a simple run-line benchmark. Published closing prices cannot establish attainable returns."],
 ["H10","Delayed reversal","19 graded games","The gain disappeared without the best day.","Inconclusive","Fading Pinnacle moves after a 15-minute delay gained 0.82 units. Later prices implied negative value. A separate historical sample failed its timing checks."],
 ["H09","Total-bases revisions","19 paired prices","Two follow prices survived the delay.","Inconclusive","We verified 98 grades after lineup posts. Only 19 had a matching two-sided starting quote. The opposite direction retained three prices after delay."],
 ["H08","Relief depletion","5,852 games","Late scoring showed no clear effect.","Inconclusive","We compared late runs allowed with an early-inning control. Predicted loss of bullpen availability had a smaller association with late scoring than with early scoring."],
 ["H07","Lineup announcements","717 selected games","Revisions rose from 3.2% to 21.2%.","Informative","In the 150 seconds after a lineup post, more games had a one-sided total-bases price revision of at least one probability point. Only four games had complete paired observations across all three checkpoints."],
 ["H06","Reliever availability","99,900 opportunities","Prior workload improved appearance forecasts.","Informative","Including outing length reduced log loss from 0.54685 to 0.54057. Predicting who pitches is only one step toward predicting the outcome. See H08 for the scoring check."],
 ["H05","Bullpen workload","6,880 games","Team totals added no forecast value.","Retired","Counting appearances over two prior days treated all relievers alike. The adjusted model trailed market probabilities, motivating the individual approach in H06."],
 ["H04","Free feed coverage","103 games","Only 38 initial panels were complete.","Informative","A historical simulation of three scheduled snapshots found one qualifying signal. Repeated prices cannot establish that the same offer remained available."],
 ["H03","Moneyline fade","499 simulated bets","Fading large moves lost 18.48 units.","Retired","The simulation took the side losing at least three percentage points from open to close. The estimated return was −3.70%. The weekly interval spanned −15.06% to +6.66%."],
 ["H02","Elo and price movement","6,083 games","The market beat the adjusted forecasts.","Retired","We trained on earlier seasons and tested from 2021 through August 2023. Even an optimistic rescaling of team ratings using the known outcomes failed to beat the raw market Brier score."],
 ["H01","Cross-book repricing","5 signals","No selected side refreshed in one minute.","Inconclusive","Five signals across three dates lost 2.77 units at the original prices. Carried quotes leave execution unverified."]
];
let data, daily, points, scenario = 0, page, rows;
let sort = 0, direction = -1;
const visible = [true,true,true];
const plot = $("#plot");
const fmt = n => n.toFixed(2).replace("-", "−");
const dateText = (d, options) => new Date(d+"T12:00:00Z").toLocaleDateString("en-US",{...options,timeZone:"UTC"});

function performanceChart(){
  daily = data.daily.filter(d=>d[0].startsWith($("#period").value));
  let m=0, r=0, peak=0, drop=0, count=0;
  points = daily.map(([date,a,b,c,x,y,z])=>{
    count += a+x;
    m += [b,b-.01*a,c][scenario];
    r += [y,y-.01*x,z][scenario];
    peak = Math.max(peak,m+r);
    drop = Math.max(drop,peak-m-r);
    return {date, net:[m+r,m,r]};
  });
  const stats = [["Net return",fmt(m+r)+" u"],["ROI",count ? fmt(100*(m+r)/count)+"%" : "—"],
                 ["Max drawdown",fmt(drop)+" u"],["Simulated bets",count]];
  $("#stats").innerHTML = stats.map(([k,v],i)=>`<div><dt>${k}</dt><dd class="${i<2 && m+r<0?"negative":""}">${v}</dd></div>`).join("");
  $("#scenario").hidden = !scenario;
  $("#scenario").textContent = "Deducting 1% of every stake"+(scenario===2?" and 2% of winning profit":"")+".";
  draw();
}

function draw(){
  if(!points || !plot.clientWidth) return;
  const w=plot.clientWidth, h=plot.clientHeight, small=w<600, left=small?41:57, right=w-8, bottom=h-31;
  const values=points.flatMap(p=>p.net.filter((_,i)=>visible[i]));
  const span=Math.max(1,Math.max(0,...values)-Math.min(0,...values));
  const step=[1,2,5,10,20,50,100].find(v=>span/v <= (small?6:9)) || 100;
  const low=Math.floor(Math.min(0,...values)/step)*step, high=Math.max(low+step,Math.ceil(Math.max(0,...values)/step)*step);
  const x=i=>left+(right-left)*i/(points.length-1), y=v=>bottom-(bottom-14)*(v-low)/(high-low);
  let svg = `<svg aria-hidden="true"><defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="#418fff" stop-opacity=".15"/><stop offset="1" stop-color="#418fff" stop-opacity="0"/></linearGradient></defs>`;
  for(let v=low;v<=high;v+=step){
    svg+=`<path d="M${left-4} ${y(v)}H${right}" stroke="${v?"#d0d8e4":"#96a5b9"}"/><text x="${left-10}" y="${y(v)+5}" text-anchor="end">${String(v).replace("-","−")} u</text>`;
  }
  const season=points.length>31;
  let previous=-100;
  for(const [i,p] of points.entries()){
    if(i && (season ? !p.date.endsWith("-15") : i%(small?7:4))) continue;
    if(x(i)-previous < (season ? 23 : 48) || x(i)>w-19) continue;
    previous=x(i);
    svg+=`<text x="${x(i)}" y="${bottom+23}" text-anchor="middle">${dateText(p.date,season?{month:"short"}:{day:"numeric",month:"short"})}</text>`;
  }
  for(const k of [0,1,2]){
    if(!visible[k])continue;
    const path=points.map((p,i)=>(i?"L":"M")+x(i).toFixed(1)+" "+y(p.net[k]).toFixed(1)).join("");
    if(k===0)svg+=`<path fill="url(#fill)" d="${path}V${bottom}H${left}Z"/>`;
    svg+=`<path stroke="${colors[k]}" stroke-width="${small?1.9:2.7}" d="${path}"/>`;
  }
  plot.innerHTML=svg+'<g></g></svg><aside hidden></aside>';
  let index=points.length-1;
  const tip=plot.querySelector("aside"), dots=plot.querySelector("g");
  const inspect=i=>{
    const next=Math.min(points.length-1,Math.max(i,0));
    if(index===next && !tip.hidden) return;
    index=next;
    const p=points[index];
    const pos=x(index);
    let marks=`<path stroke="#99a8bd" stroke-dasharray="3 4" d="M${pos} 14V${bottom}"/>`;
    let detail="<strong>"+dateText(p.date,{month:"long",day:"numeric"})+"</strong>";
    for(const [k,v] of p.net.entries()){
      if(!visible[k])continue;
      marks+=`<circle cx="${pos}" cy="${y(v)}" r="4" fill="${colors[k]}" stroke="white"/>`;
      detail+=`<p>${names[k]} <b>${fmt(v)} u</b></p>`;
    }
    dots.innerHTML=marks;
    tip.innerHTML=detail;
    tip.hidden=false;
    tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth, pos>w/2?pos-tip.offsetWidth-12:pos+12))+"px";
    plot.setAttribute("aria-valuenow",index);
    plot.setAttribute("aria-valuetext",tip.innerText);
  };
  plot.setAttribute("aria-valuemax",index);
  plot.setAttribute("aria-valuenow",index);
  plot.removeAttribute("aria-valuetext");
  plot.onpointermove=plot.onpointerdown=e=>inspect(Math.round((e.clientX-plot.getBoundingClientRect().left-left)/(right-left)*(points.length-1)));
  plot.onpointerleave=plot.onblur=()=>{tip.hidden=true; dots.innerHTML=""};
  plot.onkeydown=e=>{
    const to={ArrowLeft:index-1,ArrowRight:index+1,Home:0,End:points.length-1};
    if(e.key==="Escape")plot.onblur();
    if(Object.hasOwn(to,e.key)){e.preventDefault();inspect(to[e.key])}
  };
}

function register(){
  const term=$("#search").value.trim().toLowerCase(), filter=$("#filter").value;
  rows=studies.filter(s=>(!filter || s[4]===filter) && s.join(" ").toLowerCase().includes(term));
  rows.sort((a,b)=>direction*(sort===2?parseInt(a[2].replaceAll(",",""))-parseInt(b[2].replaceAll(",","")):a[sort].localeCompare(b[sort])));
  $("#columns").innerHTML=["ID","Study","Sample","Finding","Status"].map((text,i)=>
    `<th ${i===sort?'aria-sort="'+(direction===1?"ascending":"descending")+'"':""}><button>${text}<svg viewBox="0 0 24 24"><path d="${sort!==i||direction>0?"M6 9l6-6 6 6":""}${sort!==i||direction<0?"M6 15l6 6 6-6":""}"/></svg></button></th>`).join("");
  all("th button").forEach((b,i)=>b.onclick=()=>{direction=sort===i?-direction:1;sort=i;register();all("th button")[i].focus()});
  $("#entries").innerHTML=rows.map(([id,title,sample,finding,status,detail])=>
    `<tr><td><button aria-expanded="false" aria-label="${id} ${title}">${id}</button></td><td>${title}</td><td>${sample}</td><td>${finding}</td><td><i class="${status}"></i>${status}</td></tr>
    <tr hidden class="detail"><td colspan="5"><p><strong>${sample} · ${finding}</strong> ${detail}</p></td></tr>`).join("");
  all("#entries tr:not(.detail)").forEach(tr=>tr.onclick=()=>{
    const open=tr.classList.toggle("open");
    tr.nextElementSibling.hidden=!open;
    tr.querySelector("button").setAttribute("aria-expanded",open);
  });
  $("#empty").hidden=!!rows.length;
}

function navigate(){
  page=["studies","data"].includes(location.hash.slice(1))?location.hash.slice(1):"overview";
  all("nav a").forEach(a=>{
    if(a.hash==="#"+page) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
  $("#overview").hidden=page!=="overview";
  $("#studies").hidden=page==="data";
  $("#data").hidden=page!=="data";
  performanceChart();
  window.scrollTo(0,0);
}
function download(){
  const table=page==="studies"?[["ID","Study","Sample","Finding","Status","Method"],...rows]:
    page==="data"?[["Dataset","Records","Providers","Coverage"],...data.sources]:
    [["Date","Scenario","Daily stakes",...names.map(n=>n+" cumulative units")],
      ...points.map((p,i)=>[p.date,scenarios[scenario],daily[i][1]+daily[i][4],...p.net.map(v=>v.toFixed(6))])];
  const csv=table.map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(",")).join("\r\n");
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
  link.download="diamond-ledger-"+page+".csv";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

async function start(){
  data=await (await fetch("summary.json")).json();
  $("#credit").textContent=data.credit;
  $("#sources").innerHTML=data.sources.map(([title,n,books,scope])=>`<tr><td>${title}</td><td>${n.toLocaleString("en-US")}</td><td>${books}</td><td>${scope}</td></tr>`).join("");
  for(const month of new Set(data.daily.map(row=>row[0].slice(0,7)))){
    $("#period").add(new Option(dateText(month+"-01",{month:"long",year:"numeric"}),month));
  }
  $("#period").onchange=performanceChart;
  all(".tabs button").forEach((button,i)=>button.onclick=()=>{
    scenario=i;
    all(".tabs button").forEach((b,j)=>b.setAttribute("aria-pressed",i===j));
    performanceChart();
  });
  names.forEach((name,i)=>{
    const b=document.createElement("button");
    b.style.setProperty("--color",colors[i]);
    b.textContent=name;
    b.setAttribute("aria-pressed","true");
    b.onclick=()=>{
      if(visible[i] && visible.filter(Boolean).length===1)return;
      visible[i]=!visible[i];
      b.setAttribute("aria-pressed",visible[i]);
      draw();
    };
    $("#legend").append(b);
  });
  $("#search").oninput=$("#filter").onchange=register;
  $("#empty button").onclick=()=>{$("#search").value=$("#filter").value="";register()};
  $("#export").onclick=download;
  $("#export").disabled=false;
  $("#notice").hidden=true;
  register();
  navigate();
  window.onhashchange=navigate;
  new ResizeObserver(draw).observe(plot);
}
start().catch(()=>{$("#notice").hidden=false;$("#notice").textContent="Unable to load this research snapshot. Reload the page to retry."});
