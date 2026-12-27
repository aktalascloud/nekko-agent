"""Independent tensor readback and local validation with the Atomic host decoder."""
import sys, os, argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from quant_bf16 import *
import bf16_source as source
from gguf_reader import GGUFFile
dll.atomic_decode.argtypes=[ct.c_int]*4+[IP]*2
dll.atomic_decode.restype=ct.c_int
MODEL=D/(TITLE+'.gguf')
def decode(q,k,payload):
    n,stride=payload.shape
    check(payload.dtype==np.uint8 and payload.flags.c_contiguous and SIZE[q]*k//256==stride,'decode buffer')
    output=np.empty((n,k),np.float32)
    ok=dll.atomic_decode(q,n,k,stride,payload.ctypes.data,output.ctypes.data)
    check(ok and np.isfinite(output).all(),NAMES_Q[q])
    return output
def smoke():
    rng=np.random.default_rng(73)
    for q in (8,11,16,17,18,21,22):
        w=rng.standard_normal((64,6656),dtype=np.float32)*np.float32(.01)
        im=np.ones(w.shape[1],np.float32)
        p,reference=pack(w,q,im,.80)
        result=decode(q,w.shape[1],p)
        d=np.max(np.abs(result-reference))
        log('Atomic/GGML roundtrip',NAMES_Q[q],float(d))
        check(np.allclose(result,reference,atol=1e-7,rtol=1e-5),'dequant mismatch')
class Reader:
    def __init__(self,model):
        self.file=model
        self.info=json.loads(model.with_suffix('.json').read_bytes())
        info=self.info
        check(model.stat().st_size==info['file_size'] and digest(model)==info['sha256'],'model checksum')
        gg=GGUFFile(model)
        self.start=gg.data_start
        self.records={}
        expected=0
        check(len(gg.tensors)==len(info['tensors'])==731,'directory')
        check(gg.metadata['general.architecture']=='muse-glimmer' and not any('residual_projection' in k for k in gg.metadata),'projection flags')
        for entry,t in zip(info['tensors'],gg.tensors):
            check(t.name==entry['name'] and t.offset==expected,t.name+' offset')
            check(t.expected_bytes()==entry['bytes'] and tuple(t.shape)==tuple(entry['shape']),t.name+' shape')
            check(t.type_id==entry['q'],t.name+' type')
            self.records[t.name]=(entry,expected+self.start)
            expected+=entry['bytes']
        check(expected+self.start==model.stat().st_size,'EOF')
    def value(self,name,start=None,stop=None):
        entry,offset=self.records[name]
        q=entry['q']
        shape=tuple(reversed(entry['shape']))
        if q==0:return np.memmap(self.file,'<f4','r',offset=offset,shape=shape)
        if q==30:return np.memmap(self.file,'<u2','r',offset=offset,shape=shape)
        n,k=shape
        raw=np.memmap(self.file,np.uint8,'r',offset=offset,shape=(n,entry['bytes']//n))
        return decode(q,k,raw[start:stop])
    def check_source(self,src):
        emb=src.get('model.language_model.embed_tokens.weight')
        got=self.value('token_embd.weight')
        check(got.shape==emb.shape and hashlib.sha256(got).digest()==hashlib.sha256(emb).digest(),'embedding bytes')
        check(self.value('output_norm.weight').tobytes()==final_norm(src).tobytes(),'output norm')
        for i in range(52):
            for k in NORM_KEYS:
                arr=self.value(f'blk.{i}.{k}.weight')
                if k.endswith(('_q_norm','_k_norm')):
                    expected=struct.pack('<f',3.87 if k=='attn_q_norm' else 1.0)*128
                else:
                    raw=src.get(f'model.language_model.layers.{i}.{NAMES[k]}.weight')
                    original=np.empty((len(raw),2),np.uint16)
                    original[:,0]=0;original[:,1]=raw
                    expected=(original.view(np.float32)+1).tobytes()
                check(arr.tobytes()==expected,'norm '+str(i)+' '+k)
        log('Matched original BF16 embedding, 209 learned norms and 104 synthetic Q/K vectors')
def validate(model):
    src=Weights()
    model.check_source(src)
    ids,seg,cut=records()
    val_ids=ids[cut:]
    segments=[slice(sl.start-cut,sl.stop-cut) for sl in seg if sl.start>=cut]
    x=rms(f32(model.value('token_embd.weight')[val_ids]),CONFIG['rms_norm_eps'])
    # Reuse exact BF16 teacher states when they are present; otherwise run the teacher.
    final=PARTS/'layer-51.npy'
    stored=PARTS/'layer-51.json'
    if final.exists() and stored.exists() and digest(final)==json.loads(stored.read_bytes())['state']:
        teacher=np.load(final,allow_pickle=False)[cut:]
    else:
        teacher=x.copy()
        for i in range(52):teacher=layer(src,i,teacher,segments,lambda *_:None)
    def read_model(_,i,key):return model.value(f'blk.{i}.{key}.weight')
    original=source.read_weight
    try:
        source.read_weight=read_model
        for i in range(52):
            x=layer(src,i,x,segments,lambda *_:None)
            if i%10==0:log('Validation layer',i)
    finally:source.read_weight=original
    # Each dialogue is independent. Only evaluate next tokens of assistant messages.
    starts=[]
    for s in segments:
        markers=np.flatnonzero(val_ids[s]==200023)
        check(len(markers)==2,'chat messages')
        starts.extend(range(s.start+int(markers[-1]),s.stop-1))
    steps=np.asarray(starts,np.int32)
    target=val_ids[steps+1]
    def hidden(state):return rms(state[steps],CONFIG['rms_norm_eps'])*final_norm(src)
    ref=hidden(teacher)
    test=hidden(x)
    w=src.get('lm_head.weight')
    a=np.empty((len(steps),V),np.float32)
    b=np.empty_like(a)
    for j in range(0,V,8192):
        stop=min(j+8192,V)
        a[:,j:stop]=ref@f32(w[j:stop]).T
        b[:,j:stop]=test@model.value('output.weight',j,stop).T
    def log_probs(z):
        scale=CONFIG['output_multiplier'];cap=CONFIG['final_logit_softcapping']
        z=cap*np.tanh(z*(scale/cap))
        z-=z.max(axis=1,keepdims=True)
        return z-np.log(np.sum(np.exp(z),axis=1,keepdims=True))
    la=log_probs(a);lb=log_probs(b)
    index=np.arange(len(steps))
    metrics={'dialogues':len(segments),'teacher_forced_steps':len(steps),
             'bf16_nll':float(-la[index,target].mean()),
             'quant_nll':float(-lb[index,target].mean()),
             'argmax_agreement':float(np.mean(la.argmax(axis=1)==lb.argmax(axis=1))),
             'kl_bf16_quant':float(np.mean(np.sum(np.exp(la)*(la-lb),axis=1))),
             'hidden_cosine':float(np.mean(np.sum(ref*test,axis=1)/(np.linalg.norm(ref,axis=1)*np.linalg.norm(test,axis=1))))}
    check(all(np.isfinite(list(metrics.values()))),'metrics')
    log('Validation',metrics)
    json_write(model.file.with_suffix('.validation.json'),metrics)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--model',type=Path,default=MODEL)
    args=parser.parse_args()
    if args.smoke:smoke()
    else:validate(Reader(args.model))
