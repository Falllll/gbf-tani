(()=>{ if(window.__solHook) return "already";
 window.__solLog=[]; window.__solHook=true;
 const O=XMLHttpRequest.prototype.open, S=XMLHttpRequest.prototype.send;
 XMLHttpRequest.prototype.open=function(m,u){this.__u=u;this.__m=m;return O.apply(this,arguments)};
 XMLHttpRequest.prototype.send=function(b){const x=this;x.addEventListener('load',()=>{try{if(/arcarum3|rest|quest|resultmulti|result/.test(x.__u)) window.__solLog.push({t:Date.now(),m:x.__m,u:x.__u,req:typeof b==='string'?b.slice(0,4000):null,res:(x.responseText||'').slice(0,300000)})}catch(e){}});return S.apply(this,arguments)};
 const F=window.fetch; window.fetch=async function(i,o){const r=await F.apply(this,arguments);try{const u=typeof i==='string'?i:i.url;if(/arcarum3|rest/.test(u)){r.clone().text().then(t=>window.__solLog.push({t:Date.now(),m:(o&&o.method)||'GET',u,req:o&&typeof o.body==='string'?o.body.slice(0,4000):null,res:t.slice(0,300000)}))}}catch(e){};return r};
 return "hooked"})()
