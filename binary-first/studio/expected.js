// A separate arithmetic specification. Only the user's original sentence
// enters this function. It never reads the learned data or executable.
function requestedCurve(text){
  const context=new Set('a all brightness by each every gray grayscale image intensity it level make pixel please the values'.split(' '));
  const fail=()=>{throw Error('The independent reader could not confirm the request.')};
  if(text.length>511 || /[^A-Za-z0-9 \t\n\r]/.test(text)) fail();
  const groups=text.toLowerCase().trim().split(/\s+then\s+/);
  if(groups.length>4) fail();
  const curve=Uint8Array.from({length:256},(_,x)=>x);
  for(const group of groups){
    const terms=group.split(/\s+/).filter(t=>!context.has(t));
    const verbs=terms.filter(t=>/^[a-z]+$/.test(t));
    const numbers=terms.filter(t=>/^[1-9][0-9]{0,2}$/.test(t));
    if(verbs.length!==1 || terms.length!==1+numbers.length || numbers.length>1) fail();
    const n=Number(numbers[0]);
    if(n>255) fail();
    const word=verbs[0];
    let expression;
    if(numbers.length){
      if(['add','raise','brighten','increase'].includes(word)) expression=x=>x>255-n?255:x+n;
      else if(['subtract','lower','darken','decrease'].includes(word)) expression=x=>x<n?0:x-n;
      else fail();
    }else{
      if(['invert','negative','complement'].includes(word)) expression=x=>x^255;
      else if(['halve','half'].includes(word)) expression=x=>Math.floor(x/2);
      else if(['twice','double'].includes(word)) expression=x=>x>=128?255:x*2;
      else fail();
    }
    for(let i=0;i<256;i++) curve[i]=expression(curve[i]);
  }
  return curve;
}
function confirmCurve(request, response){
  const expected=requestedCurve(request);
  if(response.length!==256 || expected.some((v,i)=>v!==response[i]))
    throw Error('The decoded result disagrees with the requested curve. File withheld.');
  return expected;
}
