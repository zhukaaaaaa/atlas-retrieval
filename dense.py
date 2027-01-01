import numpy as np
import onnxruntime as rt
from tokenizers import Tokenizer
import sqlite3,time
from pathlib import Path

class Encoder:
    def __init__(self, root='data', *, pooling='mean', threads=4):
        self.pooling = pooling
        cfg=rt.SessionOptions()
        cfg.intra_op_num_threads=threads
        self.model=rt.InferenceSession(str(Path(root)/'model_quantized.onnx'),cfg)
        self.t=Tokenizer.from_file(str(Path(root)/'tokenizer.json'))
        self.t.enable_padding(pad_id=1,pad_token='<pad>')
        self.t.enable_truncation(max_length=64)

    def encode(self,texts):
        batch=self.t.encode_batch(texts)
        ids=np.array([t.ids for t in batch],dtype=np.int64)
        mask=np.array([t.attention_mask for t in batch],dtype=np.int64)
        data={'input_ids':ids,'attention_mask':mask,'token_type_ids':np.zeros_like(ids)}
        outputs = {o.name: o for o in self.model.get_outputs()}
        name = next((n for n in ('last_hidden_state','dense_vecs','sentence_embedding')
                     if n in outputs), next(iter(outputs)))
        out=self.model.run([name],{i.name:data[i.name] for i in self.model.get_inputs()})[0]
        if out.ndim == 2:
            v = out
        elif self.pooling == 'cls':
            v = out[:,0,:]
        else:
            v=(out*mask[:,:,None].astype('f')).sum(1)
        return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-8)

if __name__=='__main__':
    e=Encoder()
    import sys
    limit=int(sys.argv[1]) if len(sys.argv)>1 else 5000
    db=sqlite3.connect('data/index.db')
    rows=db.execute("select rowid,title,body from docs where pop>0 order by pop desc,rowid limit ?",(limit,)).fetchall()
    rows+=db.execute("select rowid,title,body from docs where url not like 'https://www.geonames.org/%'").fetchall()
    vectors=[]
    for i in range(0,len(rows),64):
        batch=[a+' '+b.split(' · ')[0] for _,a,b in rows[i:i+64]]
        vectors.append(e.encode(batch))
    np.savez('data/vectors.npz',ids=[r[0] for r in rows],vectors=np.vstack(vectors))
    print(len(rows),'vectors')
