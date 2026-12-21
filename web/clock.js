"use strict";
// Store milliseconds at turn boundaries. Derive the running time from a
// timestamp so a throttled tab or a refresh cannot reset the clock.
const ChessClock = {
  create(seconds,increment){
    const base=seconds*1000;
    return {base,increment:increment*1000,w:base,b:base,active:null,since:null};
  },
  match({w,b}){
    if(!w.seconds && !b.seconds) return null;
    return {w:w.seconds*1000 || null,b:b.seconds*1000 || null,
      increments:{w:w.increment*1000,b:b.increment*1000},active:null,since:null};
  },
  remaining(clock,side,now){
    const elapsed=clock.active===side?Math.max(0,now-clock.since):0;
    return Math.max(0,clock[side]-elapsed);
  },
  pause(clock,now){
    if(!clock?.active) return;
    clock[clock.active]=this.remaining(clock,clock.active,now);
    clock.active=clock.since=null;
  },
  start(clock,side,now){
    if(!clock || clock.active || clock[side]===null) return;
    clock.active=side;
    clock.since=now;
  },
  complete(clock,now){
    const side=clock.active;
    if(!side) return true;
    this.pause(clock,now);
    if(clock[side]===0) return false;
    clock[side]+=clock.increments?.[side]??clock.increment;
    return true;
  },
  restore(clock,times){
    clock.w=times?.w??clock.base;
    clock.b=times?.b??clock.base;
    clock.active=clock.since=null;
  },
  format(ms){
    const tenths=Math.ceil(ms/100);
    const seconds=Math.ceil(ms/1000);
    if(tenths<100) return "0:0"+Math.floor(tenths/10)+"."+tenths%10;
    return Math.floor(seconds/60)+":"+String(seconds%60).padStart(2,"0");
  }
};
if(typeof module!=="undefined") module.exports=ChessClock;
