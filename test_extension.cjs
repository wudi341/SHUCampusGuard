// Simulate Chrome, Edge, the portal and a local launch. Never open a real browser.
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const {createHmac, webcrypto} = require("node:crypto");
const page = fs.readFileSync("extension/portal.js","utf8");
const worker = fs.readFileSync("extension/verify.js","utf8");
const url = "http://192.0.2.1/eportal/index.jsp?wlanuserip=00000000";
const launchKey = "ff".repeat(32);
const stamp = String(Math.floor(Date.now()/1000));
const tag = createHmac("sha256",Buffer.from(launchKey,"hex")).update(stamp+"|"+url).digest("hex");
let listener;
vm.runInNewContext(worker, {crypto:webcrypto, TextEncoder, launchKey, importScripts(){},
    chrome:{runtime:{id:"test",onMessage:{addListener(f){listener=f;}}}}});
const verify = (sig, sender=url, checkOnly=false) => new Promise(resolve =>
    listener({url,stamp,tag:sig,checkOnly}, {id:"test",frameId:0,url:sender},resolve));
async function simulate({auth=true, challenge=false, error="", marker=true, filled=true,
                         manual=false, origin="http://192.0.2.1",checkOnly=false,
                         autofill=true, emptyUser=false, required=false, autoLogin=false,
                         operator=false, badButton=false, expect=""}={}) {
    let clicks = 0, now = 0;
    const window = {addEventListener(e,f){ if(manual && e==="keydown") f({isTrusted:true}); }};
    const hash = marker ? "#shu-"+(checkOnly?"check-":"")+stamp+"-"+tag : "";
    const location = {origin,pathname:"/eportal/index.jsp",href:url+hash,hash};
    const field = (type,empty)=>({getClientRects:()=>[1],matches:()=>autofill,type,
            tagName:"INPUT",willValidate:true,required,
            get validity(){return {valueMissing:this.required && empty};},
            get value(){throw Error("must not touch values");}});
    const input=field("password",!filled);
    const elements = {username:field("text",emptyUser),pwd:input,validCode:challenge?input:null,
        tjYesA:autoLogin?input:null,operatorPwd:operator?input:null,
        errorInfo_center:{textContent:error},loginLink:{tagName:"A",getClientRects:()=>[1],
        matches:()=>false, hasAttribute:()=>badButton, getAttribute:()=>"doauthen();",click(){clicks++;}}};
    const banner={style:{}};
    await vm.runInNewContext(page,{window,top:window,location,history:{replaceState(a,b,u){location.href=u;}},
        document:{body:{appendChild(){}},createElement:()=>banner,getElementById:id=>elements[id],readyState:"complete"},
        chrome:{runtime:{sendMessage:async data=>data.checkOnly===checkOnly && auth}},Date:{now:()=>now},
        getComputedStyle:()=>({visibility:"visible"}),setTimeout(f,ms){now+=ms; f();}});
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(input.required,required);
    assert.equal(elements.username.required,required);
    if(expect) assert.ok(banner.textContent?.includes(expect),banner.textContent);
    assert.ok(!banner.textContent?.includes("出错"));
    return clicks;
}
(async()=>{
    assert.equal(await verify("aa".repeat(32)),false);
    assert.equal(await verify(tag,url+"0000"),false);
    assert.equal(await verify(tag,url,true),false);
    assert.equal(await verify(tag),true);
    assert.equal(await verify(tag),false);
    assert.equal(await simulate(),1);
    assert.equal(await simulate({autofill:false}),1);
    assert.equal(await simulate({autofill:false,required:true}),1);
    for (const fail of [{auth:false},{challenge:true},{error:"error"},{marker:false},
                        {emptyUser:true},{badButton:true},{operator:true},{autoLogin:true},
                        {checkOnly:true,autofill:false,expect:"旧版填充标记不齐"},
                        {checkOnly:true,expect:"两个框都有浏览器标记"},
                        {filled:false},{manual:true},{origin:"http://192.0.2.1:8080"}])
        assert.equal(await simulate(fail),0);
    console.log("21 offline extension checks passed");
})().catch(e=>{console.error(e);process.exitCode=1;});
