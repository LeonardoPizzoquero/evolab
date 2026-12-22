const P=new Uint8Array(1024);
for(let i=1;i<1024;i++)P[i]=P[i>>1]+(i&1);
const EDGE=[],HOLE=[],WELL=[];
for(let a=0;a<512;a++){
 const t=(a<<1)|1025;
 EDGE[a]=3.2*P[(t^(t>>1))&1023]+.001;
 HOLE[a]=(a?6+8*P[a]:0)+.001;
 WELL[a]=~a&t&(t>>2)&511;
}
const FORMS=SHAPES.map(list=>list.map(({width,masks})=>{
 const low=[];
 for(let c=0;c<width;c++)masks.forEach((m,i)=>{if((m>>c)&1)low[c]=i+1;});
 return {width,masks,low};
}));
const BUILD=[0,-7,-10,-6,90];
const SAFE=[0,4,12,24,90];
const CASH=[0,10,25,75,300];
let gain=BUILD,left=500,dead=-2800,safe=0,fade=1,pot=0;

function value(b,y=0){
 while(y<20&&!b[y])y++;
 const pc=8-5*safe,bc=13-7*safe;
 let u=0,q=0,plug=0,h=0,ready=0,lines=0,s=0;
 let n1=0,n2=0,n3=0,n4=0;
 for(;y<20;y++){
  const r=b[y];
  if(r===1023){lines++;continue;}
  h++;
  const a=r&511,k=u&~r;
  s-=EDGE[a]+9.3*P[a^q]+HOLE[k&511];
  if(k&512)s-=plug?bc:1;
  const m=WELL[a]&~u;
  n4=n3&m;
  n3=n2&m;
  n2=n1&m;
  n1=m;
  if(m)s-=3.4*(P[n1]+P[n2]+P[n3]+P[n4]);
  plug=r&512;
  if(plug)s-=pc;
  else if(!(u&512))ready=a===511?ready+1:0;
  u|=r;
  q=a;
 }
 const e=h-(ready>3&&!safe?10:8);
 if(e>0)s-=(1+safe/2)*e*e;
 if(h>13)s-=3*(h-13)*(h-13);
 return (s-9.3*P[q^511]+(3-2*safe)*ready)*fade+pot*CASH[ready>4?4:ready]+gain[lines];
}

const tops=new Array(10).fill(20);
let spot=null,other=null,next=0;

function reply(b,piece){
 let first=0;
 while(first<20&&!b[first])first++;
 for(let c=0;c<10;c++){
  let y=first;
  while(y<20&&!((b[y]>>c)&1))y++;
  tops[c]=y;
 }
 let best=dead;
 next=dead;
 spot=other=null;
 for(const {width,masks,low} of FORMS[piece]){
  const n=masks.length;
  for(let x=0;x+width<=10;x++){
   let y=20;
   for(let c=0;c<width;c++){
    const d=tops[x+c]-low[c];
    if(d<y)y=d;
   }
   if(y<0)continue;
   for(let i=0;i<n;i++)b[y+i]|=masks[i]<<x;
   const v=value(b,y<first?y:first);
   for(let i=0;i<n;i++)b[y+i]^=masks[i]<<x;
   if(v>best){
    next=best;
    other=spot;
    best=v;
    spot=[masks,x,y];
   }else if(v>next){
    next=v;
    other=[masks,x,y];
   }
  }
 }
 return best;
}

const seen=new Map();

function mean(b){
 const key=String.fromCharCode(...b);
 let v=seen.get(key);
 if(v===undefined){
  v=0;
  for(let p=0;p<7;p++)v+=reply(b,p)/7;
  seen.set(key,v);
 }
 return v;
}

function follow(b,[masks,x,y],f){
 const c=b.slice();
 masks.forEach((m,i)=>{c[y+i]|=m<<x;});
 const d=c.filter(r=>r!==1023);
 const g=gain[20-d.length];
 while(d.length<20)d.unshift(0);
 return g+f(d);
}

function deep(b,gap,f){
 let total=0;
 for(let p=0;p<7;p++){
  const best=reply(b,p);
  let top=dead,pick=null;
  for(const s of [spot,next>best-gap?other:null]){
   const v=s?follow(b,s,mean):dead;
   if(v>top){top=v;pick=s;}
  }
  total+=f&&pick?follow(b,pick,f):top;
 }
 return total/7;
}

function rank(list,f){
 for(const m of list)m.v=f(m.rows)+gain[m.lines];
 return list.sort((a,b)=>b.v-a.v);
}

const near=(l,n,g)=>l.slice(0,n).filter(m=>m.v>l[0].v-g);

function choose(rows,piece){
 left=rows[19]?left-1:500;
 const was=safe,top=rows.findIndex(r=>r),end=left<11;
 const four=placements(rows,0).some(m=>m.lines>3)?1:0;
 safe=end||top>=0&&20-top>(was?10:12)+four?1:0;
 gain=end?CASH:safe?SAFE:BUILD;
 dead=end?-9000:-2800;
 fade=end?left>4?.15*left-.5:.1:1;
 pot=end&&left>4?1-(6/7)**(left-4):0;
 if(left===500||end||safe!==was||seen.size>30000)seen.clear();
 let lead=rank(placements(rows,piece),b=>value(b));
 if(left>1)lead=near(rank(lead.slice(0,12+8*safe),mean),5+3*safe,25+35*safe);
 if(left>2&&lead.length>1)lead=near(rank(lead,b=>deep(b,20)),3+2*safe,12+18*safe);
 if(left>3&&lead.length>1)rank(lead,b=>deep(b,20,d=>deep(d,0)));
 return lead[0];
}
