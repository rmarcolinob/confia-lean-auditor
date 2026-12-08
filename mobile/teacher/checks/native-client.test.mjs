import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
const source=await readFile(new URL('../src/client.js',import.meta.url),'utf8');
function client(plugin,native=true) {
  const window={ConfiaMobileConfig:{apiBaseUrl:'http://localhost:8891',nativeSessionEnabled:true},
    location:{origin:'https://localhost',href:'https://localhost/index.html'},
    fetch(){throw Error('Unexpected web transport');},Capacitor:{isNativePlatform:()=>native,getPlatform:()=>native?'android':'web',Plugins:{ConfiaSession:plugin}}};
  const context={window,URL,Response,AbortController,setTimeout,clearTimeout};vm.createContext(context);vm.runInContext(source,context);
  return window.ConfiaMobile;
}
test('JS adapter uses only the native plugin for Android; the bridge exposes no secret accessor',async()=>{
  const calls=[];const plugin={request:async options=>{calls.push(options);return {status:200,body:'{"role":"TEACHER"}'};}};
  const api=client(plugin);
  assert.equal((await api.json('/auth/me')).role,'TEACHER');
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[{path:'/auth/me',method:'GET',body:null}]);
  assert.equal('getToken' in api,false);assert.equal('token' in api,false);
});
test('logout without network returns an unconfirmed result and invalidates an earlier response',async()=>{
  let complete;const pending=new Promise(resolve=>complete=resolve);
  const api=client({request:()=>pending,logout:async()=>{throw Error('offline test');}});
  const earlier=api.json('/tme/home-summary');
  const rejected=assert.rejects(earlier,error=>error.status===499);
  assert.equal((await api.json('/auth/logout',{method:'POST'})).remoteConfirmed,false);
  complete({status:200,body:'{}'});await rejected;
});
test('web browser cannot opt into the native session merely through a build flag',async()=>{
  const api=client({},false);
  assert.equal(api.native,false);
  await assert.rejects(api.json('/auth/me'),/mesma origem/);
});
