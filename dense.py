import numpy as np
import onnxruntime as rt
from tokenizers import Tokenizer
import sqlite3,time

class Encoder:
    def __init__(self):
        cfg=rt.SessionOptions()
        cfg.intra_op_num_threads=4
        self.model=rt.InferenceSession('data/model_quantized.onnx',cfg)
        self.t=Tokenizer.from_file('data/tokenizer.json')
        self.t.enable_padding(pad_id=1,pad_token='<pad>')
        self.t.enable_truncation(max_length=64)

    def encode(self,texts):
        batch=self.t.encode_batch(texts)
        ids=np.array([t.ids for t in batch],dtype=np.int64)
        mask=np.array([t.attention_mask for t in batch],dtype=np.int64)
        data={'input_ids':ids,'attention_mask':mask,'token_type_ids':np.zeros_like(ids)}
        out=self.model.run(None,{i.name:data[i.name] for i in self.model.get_inputs()})[0]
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
