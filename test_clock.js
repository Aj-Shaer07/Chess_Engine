"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const clock=require("./web/clock");

test("3+2 charges only the mover and credits an instant premove once",()=>{
  const c=clock.create(180,2);
  clock.start(c,"w",1000);
  assert.equal(clock.remaining(c,"b",4500),180000);
  clock.complete(c,4500);
  assert.equal(c.w,178500);
  clock.start(c,"b",4500);
  clock.complete(c,4500);
  assert.equal(c.b,182000);
});

test("increment cannot revive a flagged clock",()=>{
  const c=clock.create(60,1);
  clock.start(c,"b",1000);
  assert.equal(clock.complete(c,61000),false);
  assert.equal(c.b,0);
  assert.equal(c.active,null);
});

test("refresh keeps elapsed time, pause freezes it, undo restores it",()=>{
  const c=clock.create(75,3);
  clock.start(c,"w",1000);
  const saved=JSON.parse(JSON.stringify(c));
  clock.start(saved,"w",6000);
  clock.pause(saved,7000);
  assert.equal(clock.remaining(saved,"w",100000),69000);
  clock.restore(saved,{w:71000,b:74000});
  assert.equal(saved.w,71000);
  assert.equal(saved.b,74000);
  clock.restore(saved);
  assert.equal(saved.w,75000);
  assert.equal(saved.b,75000);
});

test("display rounds up until time expires",()=>{
  for(const [ms,value] of [[600000,"10:00"],[59999,"1:00"],[10000,"0:10"],
                          [9801,"0:09.9"],[1,"0:00.1"],[0,"0:00.0"]]){
    assert.equal(clock.format(ms),value);
  }
});

test("a bot match credits each side's own increment",()=>{
  const c=clock.match({w:{seconds:180,increment:2},b:{seconds:60,increment:1}});
  clock.start(c,"w",1000);
  clock.complete(c,4500);
  clock.start(c,"b",5000);
  clock.complete(c,7500);
  assert.deepEqual([c.w,c.b],[178500,58500]);
});

test("unlimited sides never run or flag",()=>{
  const free={seconds:0,increment:0};
  assert.equal(clock.match({w:free,b:free}),null);
  const c=clock.match({w:free,b:{seconds:1,increment:5}});
  clock.start(c,"w",0);
  assert.equal(c.active,null);
  assert.equal(clock.complete(c,5000),true);
  clock.start(c,"b",5000);
  assert.equal(clock.complete(c,6100),false);
  assert.deepEqual([c.w,c.b],[null,0]);
});
