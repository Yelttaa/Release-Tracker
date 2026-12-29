"""Translate selected sentences using only the verified model in this workspace."""
import json
from pathlib import Path
import sys

base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from tools.fetch_model import FILES,ROOT,matches


def main():
    if not all(matches(ROOT/name,digest) for name,digest in FILES.items()):
        raise ValueError()
    sys.path.insert(0,str(base/".translation-libs"))
    import ctranslate2
    import sentencepiece
    sp=sentencepiece.SentencePieceProcessor
    src=sp(model_proto=(ROOT/"source.spm").read_bytes())
    tgt=sp(model_proto=(ROOT/"target.spm").read_bytes())
    engine=ctranslate2.Translator(str(ROOT),compute_type="int8",intra_threads=2,inter_threads=1)
    lines=json.loads(sys.stdin.buffer.read(65536))
    parts=[src.encode(line,out_type=str)+["</s>"] for line in lines]
    translated=engine.translate_batch(parts,beam_size=3,max_decoding_length=210)
    print(json.dumps([tgt.decode(item.hypotheses[0]) for item in translated]))


if __name__=="__main__":
    main()
